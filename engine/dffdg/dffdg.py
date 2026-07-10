"""
DFFDG: Dynamic Frequency-Band Filtering Domain Generalization
for Mammogram Classification

Paper: Dynamic Frequency-Band Filtering Domain Generalization for Mammogram Classification
       Multimedia Systems (2026) 32:224, DOI: 10.1007/s00530-026-02286-x

Architecture:
  Input (224x224x3) -> ResNet-50 (layer3) -> Feature Map [B, 1024, 14, 14]
    -> DFFM (frequency disentanglement + dynamic filtering)
      -> f_mid, f_low_tilde, f_high_tilde
    -> FFM (cross-attention fusion, mid-freq guided)
      -> z_f [B, 1024, 14, 14]
    -> AvgPool -> FC(2) -> benign/malignant

Key hyperparameters:
  r1 = 0.3 (low-frequency cutoff)
  r2 = 0.7 (high-frequency start)
  Backbone: ResNet-50 (ImageNet pretrained)
"""

from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models


# ──────────────────────────────────────────────
# DFFM: Dynamic Frequency-Band Filtering Module
# ──────────────────────────────────────────────

class DynamicFilter(nn.Module):
    """
    Channel attention based dynamic filtering for amplitude/phase spectra.

    Equations (13)-(16) from paper:
      S*(z) = σ(C1_1(S(z)))                    where σ = LeakyReLU
      W(z)  = δ(C1_1(σ'(C1_1(ϖ(S*(z))))))     where δ = Sigmoid, σ' = ReLU, ϖ = GAP
      Ṡ(z)  = C1_1(W(z) · S*(z))
      S̃(z)  = Ṡ(z) + S(z)                       residual connection
    """

    def __init__(self, channels: int, reduction: int = 16):
        super().__init__()
        reduced = max(channels // reduction, 8)

        self.conv_pre = nn.Conv2d(channels, channels, kernel_size=1, bias=False)
        self.leaky_relu = nn.LeakyReLU(0.2, inplace=True)

        # Channel attention (SE-like)
        self.gap = nn.AdaptiveAvgPool2d(1)
        self.fc_down = nn.Conv2d(channels, reduced, kernel_size=1, bias=False)
        self.relu = nn.ReLU(inplace=True)
        self.fc_up = nn.Conv2d(reduced, channels, kernel_size=1, bias=False)
        self.sigmoid = nn.Sigmoid()

        self.conv_post = nn.Conv2d(channels, channels, kernel_size=1, bias=False)

    def forward(self, s: torch.Tensor) -> torch.Tensor:
        """
        Args:
            s: [B, C, H, W] — amplitude or phase spectrum
        Returns:
            s_tilde: [B, C, H, W] — filtered spectrum with residual
        """
        s_star = self.leaky_relu(self.conv_pre(s))

        # Channel attention weights
        w = self.gap(s_star)
        w = self.relu(self.fc_down(w))
        w = self.sigmoid(self.fc_up(w))

        # Weighted aggregation + residual
        s_dot = self.conv_post(w * s_star)
        s_tilde = s_dot + s

        return s_tilde


class DFFM(nn.Module):
    """
    Dynamic Frequency-Band Filtering Module.

    Steps:
      1. 2D FFT → frequency domain
      2. fftshift → center zero-frequency
      3. Three-band masks: M_low (r≤r1), M_mid (r1<r≤r2), M_high (r>r2)
      4. F_mid → IFFT → f_mid (passes through directly)
      5. F_low, F_high → decompose amplitude/phase → DynamicFilter → IFFT
         → f_low_tilde, f_high_tilde

    Args:
        channels: number of feature channels
        r1: low-frequency cutoff (default 0.3)
        r2: high-frequency start (default 0.7)
    """

    def __init__(self, channels: int, r1: float = 0.3, r2: float = 0.7):
        super().__init__()
        self.r1 = r1
        self.r2 = r2

        # Two DynamicFilter instances: one for amplitude, one for phase
        # Used for both low and high frequency bands (shared weights)
        self.amp_filter = DynamicFilter(channels)
        self.phase_filter = DynamicFilter(channels)

    def _create_radial_mask(self, H: int, W: int, device: torch.device) -> torch.Tensor:
        """Create normalized radial distance map [H, W]."""
        center_h, center_w = (H - 1) / 2.0, (W - 1) / 2.0
        y = torch.arange(H, device=device, dtype=torch.float32) - center_h
        x = torch.arange(W, device=device, dtype=torch.float32) - center_w
        y, x = torch.meshgrid(y, x, indexing='ij')
        dist = torch.sqrt(y ** 2 + x ** 2)
        # Normalize so max distance = 1.0
        max_dist = torch.sqrt(torch.tensor(center_h ** 2 + center_w ** 2, device=device))
        return dist / max_dist

    def _decompose_complex(self, f: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Decompose complex tensor into amplitude and phase."""
        # f: [B, C, H, W] complex
        amp = torch.abs(f)
        phase = torch.angle(f)
        return amp, phase

    def _reconstruct_complex(self, amp: torch.Tensor, phase: torch.Tensor) -> torch.Tensor:
        """Reconstruct complex tensor from amplitude and phase."""
        real = amp * torch.cos(phase)
        imag = amp * torch.sin(phase)
        return torch.complex(real, imag)

    def _apply_dynamic_filter(self, f_complex: torch.Tensor) -> torch.Tensor:
        """
        Apply dynamic filtering to a frequency band.

        Args:
            f_complex: [B, C, H, W] complex tensor in frequency domain (fftshift-ed)
        Returns:
            f_spatial: [B, C, H, W] real tensor in spatial domain
        """
        amp, phase = self._decompose_complex(f_complex)

        # Apply channel attention to both amplitude and phase
        amp_tilde = self.amp_filter(amp)
        phase_tilde = self.phase_filter(phase)

        # Reconstruct complex and IFFT
        f_reconstructed = self._reconstruct_complex(amp_tilde, phase_tilde)
        f_spatial = torch.fft.ifft2(
            torch.fft.ifftshift(f_reconstructed, dim=(-2, -1)),
            dim=(-2, -1)
        ).real

        return f_spatial

    def forward(self, f_c: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        Args:
            f_c: [B, C, H, W] — feature map from backbone (real, spatial domain)

        Returns:
            f_low_tilde:  [B, C, H, W] — dynamically filtered low-frequency features
            f_mid:        [B, C, H, W] — mid-frequency features (passed through)
            f_high_tilde: [B, C, H, W] — dynamically filtered high-frequency features
        """
        B, C, H, W = f_c.shape
        device = f_c.device

        # Step 1: FFT → frequency domain
        F_freq = torch.fft.fft2(f_c, dim=(-2, -1))  # [B, C, H, W] complex
        F_freq = torch.fft.fftshift(F_freq, dim=(-2, -1))

        # Step 2: Create radial masks
        dist = self._create_radial_mask(H, W, device)  # [H, W]
        M_low = (dist <= self.r1).float()              # [H, W]
        M_mid = ((dist > self.r1) & (dist <= self.r2)).float()
        M_high = (dist > self.r2).float()

        # Expand to [1, 1, H, W] for broadcasting
        M_low = M_low.unsqueeze(0).unsqueeze(0)
        M_mid = M_mid.unsqueeze(0).unsqueeze(0)
        M_high = M_high.unsqueeze(0).unsqueeze(0)

        # Step 3: Split into three bands
        F_low = F_freq * M_low
        F_mid = F_freq * M_mid
        F_high = F_freq * M_high

        # Step 4: Mid-frequency → directly back to spatial domain
        f_mid = torch.fft.ifft2(
            torch.fft.ifftshift(F_mid, dim=(-2, -1)),
            dim=(-2, -1)
        ).real  # [B, C, H, W]

        # Step 5: Dynamic filtering for low and high frequencies
        f_low_tilde = self._apply_dynamic_filter(F_low)
        f_high_tilde = self._apply_dynamic_filter(F_high)

        return f_low_tilde, f_mid, f_high_tilde


# ──────────────────────────────────────────────
# FFM: Frequency-Band Fusion Module
# ──────────────────────────────────────────────

class FFM(nn.Module):
    """
    Frequency-Band Fusion Module.

    Uses mid-frequency features as Query, performs cross-attention
    with low/high frequency features as Key/Value pairs.

    Equations (20)-(23):
      f_CA(Q, K, V) = softmax(QK^T / √d) V
      f_low'  = f_CA(f_mid, f_low_tilde, f_low_tilde)
      f_high' = f_CA(f_mid, f_high_tilde, f_high_tilde)
      z_f = ReLU(f_low' + f_mid + f_high')
    """

    def __init__(self, channels: int):
        super().__init__()
        self.scale = channels ** -0.5

        # Q projection from mid-frequency
        self.q_proj = nn.Linear(channels, channels, bias=False)

        # K, V projections from low-frequency
        self.k_low_proj = nn.Linear(channels, channels, bias=False)
        self.v_low_proj = nn.Linear(channels, channels, bias=False)

        # K, V projections from high-frequency
        self.k_high_proj = nn.Linear(channels, channels, bias=False)
        self.v_high_proj = nn.Linear(channels, channels, bias=False)

    def _cross_attention(
        self,
        q: torch.Tensor,
        k: torch.Tensor,
        v: torch.Tensor,
    ) -> torch.Tensor:
        """
        Cross-attention: softmax(QK^T / √d) V

        Args:
            q: [B, N, C] — Query
            k: [B, N, C] — Key
            v: [B, N, C] — Value
        Returns:
            out: [B, N, C]
        """
        attn = torch.softmax(q @ k.transpose(-2, -1) * self.scale, dim=-1)  # [B, N, N]
        return attn @ v  # [B, N, C]

    def forward(
        self,
        f_mid: torch.Tensor,
        f_low_tilde: torch.Tensor,
        f_high_tilde: torch.Tensor,
    ) -> torch.Tensor:
        """
        Args:
            f_mid:        [B, C, H, W]
            f_low_tilde:  [B, C, H, W]
            f_high_tilde: [B, C, H, W]
        Returns:
            z_f: [B, C, H, W] — fused feature map
        """
        B, C, H, W = f_mid.shape
        N = H * W

        # Flatten spatial → [B, N, C]
        f_mid_t = f_mid.view(B, C, N).transpose(1, 2).contiguous()
        f_low_t = f_low_tilde.view(B, C, N).transpose(1, 2).contiguous()
        f_high_t = f_high_tilde.view(B, C, N).transpose(1, 2).contiguous()

        # Project Q, K, V
        Q = self.q_proj(f_mid_t)           # [B, N, C]
        K_low = self.k_low_proj(f_low_t)   # [B, N, C]
        V_low = self.v_low_proj(f_low_t)   # [B, N, C]
        K_high = self.k_high_proj(f_high_t)
        V_high = self.v_high_proj(f_high_t)

        # Cross-attention for low frequency
        f_low_refined = self._cross_attention(Q, K_low, V_low)      # [B, N, C]

        # Cross-attention for high frequency
        f_high_refined = self._cross_attention(Q, K_high, V_high)   # [B, N, C]

        # Reshape back to spatial
        f_low_refined = f_low_refined.transpose(1, 2).view(B, C, H, W).contiguous()
        f_high_refined = f_high_refined.transpose(1, 2).view(B, C, H, W).contiguous()

        # Element-wise sum + ReLU
        z_f = F.relu(f_low_refined + f_mid + f_high_refined)

        return z_f


# ──────────────────────────────────────────────
# DFFDG: Full Model
# ──────────────────────────────────────────────

class DFFDG(nn.Module):
    """
    Dynamic Frequency-Band Filtering Domain Generalization model.

    Pipeline:
      Image (224×224×3) → ResNet-50 layer3 → [B, 1024, 14, 14]
        → DFFM → f_low_tilde, f_mid, f_high_tilde
        → FFM → z_f [B, 1024, 14, 14]
        → AdaptiveAvgPool2d → [B, 1024]
        → FC(1024, 2) → logits [B, 2]

    Args:
        pretrained: use ImageNet pretrained ResNet-50 backbone
        num_classes: output classes (default 2: benign/malignant)
        r1, r2: DFFM frequency band cutoffs
    """

    def __init__(
        self,
        pretrained: bool = True,
        num_classes: int = 2,
        r1: float = 0.3,
        r2: float = 0.7,
    ):
        super().__init__()

        # ── Backbone: ResNet-50 truncated at layer3 ──
        resnet = models.resnet50(weights="IMAGENET1K_V1" if pretrained else None)
        self.backbone = nn.Sequential(
            resnet.conv1,
            resnet.bn1,
            resnet.relu,
            resnet.maxpool,
            resnet.layer1,
            resnet.layer2,
            resnet.layer3,  # output: [B, 1024, 14, 14]
        )
        backbone_channels = 1024  # ResNet-50 layer3 output channels

        # ── DFFM ──
        self.dffm = DFFM(channels=backbone_channels, r1=r1, r2=r2)

        # ── FFM ──
        self.ffm = FFM(channels=backbone_channels)

        # ── Classification head ──
        self.avgpool = nn.AdaptiveAvgPool2d(1)
        self.classifier = nn.Linear(backbone_channels, num_classes)

    def forward(self, x: torch.Tensor) -> dict:
        """
        Args:
            x: [B, 3, 224, 224] — input mammogram

        Returns:
            dict with:
              'logits': [B, num_classes]
              'features': [B, 1024] — feature vector before FC
              'z_f': [B, 1024, 14, 14] — fused frequency feature map
        """
        # Backbone feature extraction
        f_c = self.backbone(x)  # [B, 1024, 14, 14]

        # DFFM: frequency disentanglement + dynamic filtering
        f_low_tilde, f_mid, f_high_tilde = self.dffm(f_c)

        # FFM: cross-attention fusion
        z_f = self.ffm(f_mid, f_low_tilde, f_high_tilde)  # [B, 1024, 14, 14]

        # Classification
        pooled = self.avgpool(z_f).flatten(1)  # [B, 1024]
        logits = self.classifier(pooled)       # [B, num_classes]

        return {
            'logits': logits,
            'features': pooled,
            'z_f': z_f,
        }


# ──────────────────────────────────────────────
# Helper: model summary
# ──────────────────────────────────────────────

def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())


def count_trainable_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


if __name__ == "__main__":
    model = DFFDG(pretrained=True)
    total = count_parameters(model)
    trainable = count_trainable_parameters(model)
    print(f"DFFDG total parameters: {total:,}")
    print(f"DFFDG trainable parameters: {trainable:,}")

    # Quick shape test
    x = torch.randn(2, 3, 224, 224)
    with torch.no_grad():
        out = model(x)
    print(f"Input:  {tuple(x.shape)}")
    print(f"Logits: {tuple(out['logits'].shape)}")
    print(f"Features: {tuple(out['features'].shape)}")
    print(f"z_f: {tuple(out['z_f'].shape)}")
