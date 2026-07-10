from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from torchvision import transforms

# ── Dynamic import of GMIC from original file (has hyphen in filename) ──
_ENGINE_DIR = Path(__file__).resolve().parent.parent.parent / "engine"
_lasgam_path = _ENGINE_DIR / "lasgam-128-6.py"

if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

_lasgam_spec = importlib.util.spec_from_file_location("lasgam_module", str(_lasgam_path))
if _lasgam_spec is None or _lasgam_spec.loader is None:
    raise ImportError(f"Could not load LAS-GAM module from {_lasgam_path}")
_lasgam_module = importlib.util.module_from_spec(_lasgam_spec)
_lasgam_spec.loader.exec_module(_lasgam_module)
GMIC = _lasgam_module.GMIC
VIEWS = _lasgam_module.VIEWS


class GMICWithCAM(GMIC):
    """
    Subclass of GMIC that captures CAM heatmaps, ROI coordinates, and SSIM scores
    as instance attributes during forward().

    After forward(), these attributes are available:
        _cam_l_raw / _cam_r_raw   — [1, 1, 19, 19] raw CAM (before sigmoid)
        _cam_l_sig / _cam_r_sig   — [1, 1, 19, 19] sigmoid CAM (probability)
        _coor_l    / _coor_r      — [1, 2] ROI coordinates in feature-map space [y, x]
        _ssim_scores               — [1, crop_num] SSIM scores
        _min_ssim_idx              — [1] index of minimum SSIM (most asymmetric)
    """

    def select_patches_based_on_ssim(self, l_patches, r_patches, coordinates, l_o):
        """Overridden to also store SSIM scores as an instance attribute."""
        batch_size, crop_num, channels, h, w = l_patches.shape
        ssim_scores = torch.zeros(batch_size, crop_num, device=l_patches.device)
        for b in range(batch_size):
            for c in range(crop_num):
                ssim_scores[b, c] = self.ssim(
                    l_patches[b, c].unsqueeze(0),
                    r_patches[b, c].unsqueeze(0),
                )
        min_ssim_indices = torch.topk(ssim_scores, 2, dim=1, largest=False).indices
        selected_l_patches = torch.stack(
            [l_o[b, min_ssim_indices[b]] for b in range(batch_size)]
        )
        min_indices = torch.argmin(ssim_scores, dim=1)
        min_coordinates = coordinates[torch.arange(batch_size), min_indices]

        # Store intermediates
        self._ssim_scores = ssim_scores.detach()
        self._min_ssim_idx = min_indices.detach()

        return selected_l_patches, min_coordinates

    def forward(self, x):
        """Identical to GMIC.forward() but stores intermediate tensors."""
        # ── Build view dict ──
        image_dict = {
            "L-CC": x[:, 0],
            "L-MLO": x[:, 1],
            "R-CC": x[:, 2],
            "R-MLO": x[:, 3],
        }

        feature_dict = self.four_view_resnet(image_dict)

        # ── CAM computation (MLO views only) ──
        cam_r = self.camr(feature_dict["R-MLO"])
        cam_l = self.camr(feature_dict["L-MLO"])
        cam_r_sig = torch.sigmoid(cam_r)
        cam_l_sig = torch.sigmoid(cam_l)

        # ── ROI retrieval based on CAM + asymmetry ──
        l_main_patch, r_in_l_patch, l_coor, l_o = self.retrieve_roi(
            image_dict["L-MLO"], cam_l_sig, image_dict["R-MLO"])
        r_main_patch, l_in_r_patch, r_coor, r_o = self.retrieve_roi(
            image_dict["R-MLO"], cam_r_sig, image_dict["L-MLO"])

        select_l, coor_l = self.select_patches_based_on_ssim(
            l_main_patch, r_in_l_patch, l_coor, l_o)
        select_r, coor_r = self.select_patches_based_on_ssim(
            r_main_patch, l_in_r_patch, r_coor, r_o)

        # ── CAM probability pooling ──
        l_cam_prb = self.average_pooling_in_rectangles(cam_l_sig, coor_l, 4, 4)
        r_cam_prb = self.average_pooling_in_rectangles(cam_r_sig, coor_l, 4, 4)
        cam_f = (l_cam_prb + r_cam_prb) / 2
        cam_final = torch.cat((1 - cam_f, cam_f), dim=1)

        # ── Local branch ──
        bl, nvl, cl, hl, wl = select_l.size()
        br, nvr, cr, hr, wr = select_r.size()
        select_l = select_l.view(bl * nvl, cl, hl, wl)
        select_r = select_r.view(br * nvr, cr, hr, wr)

        feature_local_l = self.local(select_l)
        feature_local_r = self.local(select_r)

        l_flat = feature_local_l.flatten(start_dim=1)
        l_con = l_flat.view(bl, -1)
        r_flat = feature_local_r.flatten(start_dim=1)
        r_con = r_flat.view(br, -1)

        concat_local = torch.cat((l_con, r_con), dim=1)
        output_local = self.local_head(concat_local)

        # ── Global branch with cross-view attention ──
        feature_dict["L-MLO"], feature_dict["L-CC"] = self.cross_view_attention(
            feature_dict["L-MLO"], feature_dict["L-CC"])
        feature_dict["R-MLO"], feature_dict["R-CC"] = self.cross_view_attention(
            feature_dict["R-MLO"], feature_dict["R-CC"])

        h_global = self.all_views_avg_pool(feature_dict)
        concat_global = torch.cat(
            [h_global[VIEWS.L_CC], h_global[VIEWS.L_MLO],
             h_global[VIEWS.R_CC], h_global[VIEWS.R_MLO]],
            dim=1)
        output_global = self.global_head(concat_global)

        # ── Fusion branch ──
        concat_fusion = torch.cat((concat_global, concat_local), dim=1)
        output_fusion = self.fusion_head(concat_fusion)

        # ── Store intermediates for downstream extraction ──
        self._cam_l_raw = cam_l.detach()
        self._cam_r_raw = cam_r.detach()
        self._cam_l_sig = cam_l_sig.detach()
        self._cam_r_sig = cam_r_sig.detach()
        self._coor_l = coor_l.detach()
        self._coor_r = coor_r.detach()

        return output_fusion, output_local, output_global, cam_final, concat_fusion


class LASGAMInference:
    """LAS-GAM 4-view mammogram diagnosis inference wrapper.

    Lazy-loads the model checkpoint on first use. Uses mammogram-specific
    normalisation (NOT ImageNet): mean=[0.203,0.203,0.203], std=[0.148,0.148,0.148].
    """

    def __init__(
        self,
        checkpoint_path: Optional[str] = None,
        device: Optional[str] = None,
    ):
        from backend.core.config import settings

        self.checkpoint_path = checkpoint_path or settings.LASGAM_CHECKPOINT
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.transform = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.203, 0.203, 0.203],
                std=[0.148, 0.148, 0.148],
            ),
        ])
        self._model: Optional[GMICWithCAM] = None

    # ── Internals ──

    @property
    def model(self) -> GMICWithCAM:
        if self._model is None:
            self._model = self._load_model()
        return self._model

    def _load_model(self) -> GMICWithCAM:
        model = GMICWithCAM(input_channels=3)
        state = torch.load(self.checkpoint_path, map_location="cpu")
        if isinstance(state, dict) and "model_state_dict" in state:
            state = state["model_state_dict"]
        model.load_state_dict(state, strict=False)
        model.to(self.device)
        model.eval()
        return model

    # ── Inference ──

    @torch.no_grad()
    def predict(self, images: Dict[str, Image.Image]) -> Dict[str, Any]:
        """Run 4-view diagnosis.

        Args:
            images: {"L-CC": PIL.Image, "L-MLO": PIL.Image,
                     "R-CC": PIL.Image, "R-MLO": PIL.Image}

        Returns:
            fusion_score:   float — malignant probability (fusion head)
            fusion_pred:    int   — 0=benign, 1=malignant
            local_score:    float — local branch probability
            global_score:   float — global branch probability
            cam_score:      float — CAM-based probability
            cam_heatmaps:   {"L-MLO": np.ndarray[19,19],
                             "R-MLO": np.ndarray[19,19]}
            roi_coords:     {"L-MLO": [y, x], "R-MLO": [y, x]}
                            feature-map space (0–18)
            asymmetry_score: float — 1 - min_ssim
        """
        view_order = ["L-CC", "L-MLO", "R-CC", "R-MLO"]
        view_tensors = []
        for v in view_order:
            img = images[v].convert("RGB")
            t = self.transform(img)
            view_tensors.append(t)

        x = torch.stack(view_tensors, dim=0).unsqueeze(0).to(self.device)

        output_fusion, output_local, output_global, cam_final, _ = self.model(x)

        fusion_prob = float(torch.softmax(output_fusion, dim=1)[0, 1].item())
        fusion_pred = int(torch.argmax(output_fusion, dim=1).item())
        local_prob = float(torch.softmax(output_local, dim=1)[0, 1].item())
        global_prob = float(torch.softmax(output_global, dim=1)[0, 1].item())
        cam_prob = float(torch.softmax(cam_final, dim=1)[0, 1].item())

        # CAM heatmaps [19, 19]
        cam_heatmaps = {
            "L-MLO": self.model._cam_l_sig[0, 0].cpu().numpy(),
            "R-MLO": self.model._cam_r_sig[0, 0].cpu().numpy(),
        }

        # ROI coordinates in feature-map space (0–18)
        roi_coords = {
            "L-MLO": [
                int(self.model._coor_l[0, 0].item()),
                int(self.model._coor_l[0, 1].item()),
            ],
            "R-MLO": [
                int(self.model._coor_r[0, 0].item()),
                int(self.model._coor_r[0, 1].item()),
            ],
        }

        # Asymmetry score = 1 - min SSIM
        midx = int(self.model._min_ssim_idx[0].item())
        min_ssim = float(self.model._ssim_scores[0, midx].item())
        asymmetry = 1.0 - min_ssim

        # Full SSIM per-patch distribution
        ssim_scores_list: List[float] = self.model._ssim_scores[0].cpu().tolist()

        return {
            "fusion_score": fusion_prob,
            "fusion_pred": fusion_pred,
            "local_score": local_prob,
            "global_score": global_prob,
            "cam_score": cam_prob,
            "cam_heatmaps": cam_heatmaps,
            "roi_coords": roi_coords,
            "asymmetry_score": asymmetry,
            "ssim_scores": ssim_scores_list,
        }

    # ── Coordinate conversion ──

    @staticmethod
    def feature_to_image_coords(coor_f: List[int]) -> Tuple[int, int]:
        """Convert feature-map coords [y, x] (0–18) to image-pixel coords (0–599).

        GMIC padding:
            pad_h = (crop_size - H % crop_size) % crop_size  = 40
            pad_w = 40
            pad_left = pad_top = 20
        """
        fy, fx = coor_f
        factor_inv = 600.0 / 19.0
        crop_size = 128
        img_size = 600

        # Reverse factor: padded_image_coord ≈ feature_coord * 600/19
        padded_y = fy * factor_inv
        padded_x = fx * factor_inv

        # Compute padding that GMIC.retrieve_roi() applies
        pad_h = (crop_size - img_size % crop_size) % crop_size  # 40
        pad_w = pad_h
        pad_top = pad_h // 2  # 20
        pad_left = pad_w // 2  # 20

        img_y = int(round(padded_y - pad_top))
        img_x = int(round(padded_x - pad_left))

        # Clamp to valid range
        img_y = max(0, min(img_y, img_size - 1))
        img_x = max(0, min(img_x, img_size - 1))

        return img_y, img_x
