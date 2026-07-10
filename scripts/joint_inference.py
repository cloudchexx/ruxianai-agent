from __future__ import annotations

"""
joint_inference.py — 2-stage cascade inference for mammogram diagnosis.

Stage 1: DFFDG (per-view screening, benign/malignant)
Stage 2: LAS-GAM (4-view diagnosis with CAM + SSIM asymmetry)

Usage:
    python joint_inference.py                                        # full dataset, scores only
    python joint_inference.py --max-patients 10                      # first 10 patients only
    python joint_inference.py --save-visualizations                  # full dataset + CAM/ROI output
    python joint_inference.py --max-patients 5 --save-visualizations # 5 patients + CAM/ROI
"""

import argparse
import importlib.util
import json
import os
import random
import re
import sys
from collections import OrderedDict

import numpy as np
from PIL import Image
from sklearn.metrics import roc_auc_score, accuracy_score, roc_curve

# Try to import Otsu thresholding (may not be available in all envs)
try:
    from skimage.filters import threshold_otsu as _threshold_otsu_func
    _HAS_OTSU = True
except ImportError:
    _HAS_OTSU = False
    _threshold_otsu_func = None

import torch
import torch.nn.functional as F
from torchvision import transforms

# ── Add engine path so we can import model classes ──
ENGINE_DIR = "/root/autodl-tmp/work/engine"
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

# ── Dynamic model imports ──
# NOTE: lasgam-128-6.py contains a hyphen → cannot use regular import;
#       use importlib.util.spec_from_file_location instead.
_lasgam_spec = importlib.util.spec_from_file_location(
    "lasgam_module",
    os.path.join(ENGINE_DIR, "lasgam-128-6.py"),
)
_lasgam_module = importlib.util.module_from_spec(_lasgam_spec)
_lasgam_spec.loader.exec_module(_lasgam_module)
GMIC = _lasgam_module.GMIC
VIEWS = _lasgam_module.VIEWS

from dffdg import DFFDG

# ── Paths ──
DATA_ROOT = "/root/autodl-tmp/data/ddsm_gray_600"
DFFDG_WEIGHTS = "/root/autodl-tmp/work/checkpoints/dffdg_best.pth"
LASGAM_WEIGHTS = "/root/autodl-tmp/work/checkpoints/lasgam_best.pth"
OUTPUT_DIR = "/root/autodl-tmp/work/output"

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# View order expected by LAS-GAM (index order into the 4-view tensor)
VIEW_ORDER = ["L-CC", "L-MLO", "R-CC", "R-MLO"]

# ── Normalisation transforms ──
# DFFDG: ImageNet stats (ResNet-50 pretrained)
dffdg_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406],
                         std=[0.229, 0.224, 0.225]),
])

# LAS-GAM: mammogram-specific stats (no resize — keep original 600×600)
lasgam_transform = transforms.Compose([
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.203, 0.203, 0.203],
                         std=[0.148, 0.148, 0.148]),
])

# Pattern to extract view label from filename, e.g. "C_0029_1.LEFT_CC.jpg"
VIEW_PATTERN = re.compile(r"(LEFT_CC|LEFT_MLO|RIGHT_CC|RIGHT_MLO)", re.IGNORECASE)

# Map dataset filename view tags to canonical VIEW_ORDER names
VIEW_TAG_MAP = {
    "LEFT_CC": "L-CC",
    "LEFT_MLO": "L-MLO",
    "RIGHT_CC": "R-CC",
    "RIGHT_MLO": "R-MLO",
}

# GMIC uses self.factor = 19 / 600 to map from image-pixel space to feature-map space.
# We invert this to convert feature-map coords back to original image space.
_FACTOR = 19.0 / 600.0
_FACTOR_INV = 600.0 / 19.0
_IMG_SIZE = 600
_CROP_SIZE = 128


# ──────────────────────────────────────────────
# GMICWithCAM — wrapper that exposes intermediates
# ──────────────────────────────────────────────

class GMICWithCAM(GMIC):
    """
    Subclass of GMIC that overrides forward() to also capture
    intermediate CAM heatmaps, ROI coordinates, and SSIM scores
    as instance attributes.

    Instance attributes populated after forward():
        _cam_l_raw  / _cam_r_raw  — [B, 1, 19, 19] raw CAM (before sigmoid)
        _cam_l_sig  / _cam_r_sig  — [B, 1, 19, 19] sigmoid CAM (probability)
        _coor_l     / _coor_r     — [B, 2] most-asymmetric ROI coords in feature-map space [y, x]
        _ssim_scores               — [B, crop_num] SSIM scores for all candidate patches
        _min_ssim_idx              — [B] index of the minimum SSIM (most asymmetric)
    """

    def select_patches_based_on_ssim(self, l_patches, r_patches, coordinates, l_o):
        """
        Overridden to also store SSIM scores as an instance attribute.
        Otherwise identical to GMIC.select_patches_based_on_ssim().
        """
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
        """
        Identical to GMIC.forward() but also stores intermediate
        tensors as instance attributes.
        Returns original 5-tuple for backward compatibility.
        """
        # ── Build view dict ──
        image_dict = {
            "L-CC": x[:, 0, :, :, :],
            "L-MLO": x[:, 1, :, :, :],
            "R-CC": x[:, 2, :, :, :],
            "R-MLO": x[:, 3, :, :, :],
        }

        feature_dict = self.four_view_resnet(image_dict)  # [B, 512, 19, 19]

        # ── CAM computation (MLO views only) ──
        cam_r = self.camr(feature_dict["R-MLO"])  # [B, 1, 19, 19]
        cam_l = self.camr(feature_dict["L-MLO"])  # [B, 1, 19, 19]
        cam_r_sig = torch.sigmoid(cam_r)
        cam_l_sig = torch.sigmoid(cam_l)  # [B, 1, 19, 19] saliency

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
        cam_final = torch.cat((1 - cam_f, cam_f), dim=1)  # [B, 2]

        # ── Local branch ──
        bl, nvl, cl, hl, wl = select_l.size()
        br, nvr, cr, hr, wr = select_r.size()
        select_l = select_l.view(bl * nvl, cl, hl, wl)
        select_r = select_r.view(br * nvr, cr, hr, wr)

        feature_local_l = self.local(select_l)  # [B*2, 512, 1, 1]
        feature_local_r = self.local(select_r)  # [B*2, 512, 1, 1]

        l_flat = feature_local_l.flatten(start_dim=1)  # [B*2, 512]
        l_con = l_flat.view(bl, -1)  # [B, 1024]
        r_flat = feature_local_r.flatten(start_dim=1)
        r_con = r_flat.view(br, -1)  # [B, 1024]

        concat_local = torch.cat((l_con, r_con), dim=1)  # [B, 2048]
        output_local = self.local_head(concat_local)  # [B, 2]

        # ── Global branch with cross-view attention ──
        feature_dict["L-MLO"], feature_dict["L-CC"] = self.cross_view_attention(
            feature_dict["L-MLO"], feature_dict["L-CC"])
        feature_dict["R-MLO"], feature_dict["R-CC"] = self.cross_view_attention(
            feature_dict["R-MLO"], feature_dict["R-CC"])

        h_global = self.all_views_avg_pool(feature_dict)
        concat_global = torch.cat(
            [h_global[VIEWS.L_CC], h_global[VIEWS.L_MLO],
             h_global[VIEWS.R_CC], h_global[VIEWS.R_MLO]],
            dim=1)  # [B, 2048]
        output_global = self.global_head(concat_global)  # [B, 2]

        # ── Fusion branch ──
        concat_fusion = torch.cat((concat_global, concat_local), dim=1)  # [B, 4096]
        output_fusion = self.fusion_head(concat_fusion)  # [B, 2]

        # ── Store intermediates for downstream extraction ──
        self._cam_l_raw = cam_l.detach()       # [B, 1, 19, 19]
        self._cam_r_raw = cam_r.detach()       # [B, 1, 19, 19]
        self._cam_l_sig = cam_l_sig.detach()   # [B, 1, 19, 19]
        self._cam_r_sig = cam_r_sig.detach()   # [B, 1, 19, 19]
        self._coor_l = coor_l.detach()          # [B, 2] feature-map space [y, x]
        self._coor_r = coor_r.detach()          # [B, 2] feature-map space [y, x]

        return output_fusion, output_local, output_global, cam_final, concat_fusion


# ──────────────────────────────────────────────
# Helper: feature-map → original image coords
# ──────────────────────────────────────────────

def _feature_to_image_coords(coor_f: torch.Tensor, batch_idx: int = 0) -> tuple[int, int]:
    """
    Convert feature-map coordinates [y, x] (0–18 range) back to
    approximate original-image pixel coordinates (0–599 range).

    GMIC padding:
        pad_h = (crop_size - H % crop_size) % crop_size  = 40
        pad_w = 40
        pad_left = pad_top = 20

    Coords from retrieve_roi are in padded-image space before factor
    multiplication, so we must reverse both the factor and the pad offset.
    """
    fy = float(coor_f[batch_idx, 0].item())
    fx = float(coor_f[batch_idx, 1].item())

    # Reverse factor: padded_image_coord ≈ feature_coord * 600/19
    padded_y = fy * _FACTOR_INV
    padded_x = fx * _FACTOR_INV

    # Compute padding that GMIC.retrieve_roi() applies
    pad_h = (_CROP_SIZE - _IMG_SIZE % _CROP_SIZE) % _CROP_SIZE  # 40
    pad_w = (_CROP_SIZE - _IMG_SIZE % _CROP_SIZE) % _CROP_SIZE  # 40
    pad_top = pad_h // 2  # 20
    pad_left = pad_w // 2  # 20

    img_y = int(round(padded_y - pad_top))
    img_x = int(round(padded_x - pad_left))

    # Clamp to valid range
    img_y = max(0, min(img_y, _IMG_SIZE - 1))
    img_x = max(0, min(img_x, _IMG_SIZE - 1))

    return img_y, img_x


# ──────────────────────────────────────────────
# Breast mask helpers
# ──────────────────────────────────────────────

def create_breast_mask(image_path: str, threshold: int = 20) -> np.ndarray:
    """
    Create a binary breast mask from a grayscale mammogram.

    Breast tissue is bright (higher pixel values) against a near-black
    background. Uses Otsu's method when available (skimage), otherwise
    falls back to a fixed threshold.

    Args:
        image_path: path to the original JPEG mammogram.
        threshold: fixed threshold fallback (0–255), used only when
                   skimage.filters.threshold_otsu is unavailable.

    Returns:
        mask: [H, W] bool array — True where breast tissue is present.
    """
    img = Image.open(image_path).convert("L")
    arr = np.array(img, dtype=np.uint8)  # [H, W], 0–255

    if _HAS_OTSU and _threshold_otsu_func is not None:
        thresh = _threshold_otsu_func(arr)
    else:
        thresh = threshold

    return arr > thresh


def is_roi_in_breast(mask: np.ndarray, x: int, y: int,
                     width: int, height: int) -> bool:
    """
    Check whether at least 50 % of the ROI area overlaps with breast tissue.

    Args:
        mask: [H, W] bool breast mask.
        x, y: top-left corner of ROI in image-pixel space.
        width, height: dimensions of the ROI bounding box.

    Returns:
        True if >= 50 % of the (clamped) ROI area is inside the breast mask.
    """
    h, w = mask.shape
    # Clamp to valid image bounds
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(w, x + width)
    y2 = min(h, y + height)
    if x2 <= x1 or y2 <= y1:
        return False

    roi_region = mask[y1:y2, x1:x2]
    if roi_region.size == 0:
        return False

    breast_fraction = float(np.sum(roi_region)) / roi_region.size
    return breast_fraction >= 0.5


def filter_and_align_rois(
    mask_l: np.ndarray,
    mask_r: np.ndarray,
    coor_l: torch.Tensor,
    coor_r: torch.Tensor,
) -> dict:
    """
    Validate ROI coordinates against breast masks and mirror when one side
    falls outside breast tissue.

    Args:
        mask_l: [H, W] breast mask for L-MLO view.
        mask_r: [H, W] breast mask for R-MLO view.
        coor_l: [B, 2] tensor — L-MLO ROI in feature-map space [y, x].
        coor_r: [B, 2] tensor — R-MLO ROI in feature-map space [y, x].

    Returns:
        dict with:
            coor_l  : (x, y) image-space tuple or None
            coor_r  : (x, y) image-space tuple or None
            status  : "both_valid" | "l_only_valid" | "r_only_valid" | "none_valid"
            mapped_l: True if L side was copied from R side
            mapped_r: True if R side was copied from L side
    """
    # Convert feature-map → image-pixel coords
    ly_img, lx_img = _feature_to_image_coords(coor_l, batch_idx=0)
    ry_img, rx_img = _feature_to_image_coords(coor_r, batch_idx=0)

    l_valid = is_roi_in_breast(mask_l, lx_img, ly_img, _CROP_SIZE, _CROP_SIZE)
    r_valid = is_roi_in_breast(mask_r, rx_img, ry_img, _CROP_SIZE, _CROP_SIZE)

    if l_valid and r_valid:
        return {
            "coor_l": (lx_img, ly_img),
            "coor_r": (rx_img, ry_img),
            "status": "both_valid",
            "mapped_l": False,
            "mapped_r": False,
        }
    elif l_valid and not r_valid:
        # Mirror L ROI onto R side
        return {
            "coor_l": (lx_img, ly_img),
            "coor_r": (lx_img, ly_img),
            "status": "l_only_valid",
            "mapped_l": False,
            "mapped_r": True,
        }
    elif not l_valid and r_valid:
        # Mirror R ROI onto L side
        return {
            "coor_l": (rx_img, ry_img),
            "coor_r": (rx_img, ry_img),
            "status": "r_only_valid",
            "mapped_l": True,
            "mapped_r": False,
        }
    else:
        return {
            "coor_l": None,
            "coor_r": None,
            "status": "none_valid",
            "mapped_l": False,
            "mapped_r": False,
        }


# ──────────────────────────────────────────────
# Visualisation helpers
# ──────────────────────────────────────────────

def _ensure_output_dirs():
    """Create output subdirectories if they don't exist."""
    for sub in ("cam", "roi"):
        p = os.path.join(OUTPUT_DIR, sub)
        os.makedirs(p, exist_ok=True)


def save_cam_heatmap(
    cam_sig: torch.Tensor,
    original_img_path: str,
    save_path: str,
    view_label: str,
) -> None:
    """
    Upsample a [1, 1, 19, 19] CAM to [600, 600] and overlay it
    as a colour heatmap onto the original grayscale mammogram.

    Args:
        cam_sig: sigmoid CAM tensor [B=1, 1, 19, 19].
        original_img_path: path to the original JPEG for the same view.
        save_path: destination PNG path.
        view_label: e.g. "L-MLO" or "R-MLO" (for logging).
    """
    # Lazy import to avoid overhead when --save-visualizations is off
    import matplotlib.pyplot as plt

    # Upsample CAM to original image size
    cam_up = F.interpolate(cam_sig, size=(_IMG_SIZE, _IMG_SIZE),
                           mode="bilinear", align_corners=False)  # [1, 1, 600, 600]
    cam_np = cam_up[0, 0].cpu().numpy()  # [600, 600]

    # Load original image as grayscale numpy array
    orig = Image.open(original_img_path).convert("L")  # grayscale
    orig_np = np.array(orig, dtype=np.float32) / 255.0  # [600, 600] in [0, 1]

    # Create overlay figure
    fig, ax = plt.subplots(figsize=(6, 6), dpi=100)
    ax.imshow(orig_np, cmap="gray", vmin=0, vmax=1)
    im = ax.imshow(cam_np, cmap="jet", alpha=0.5, vmin=0, vmax=1)
    ax.set_title(f"{view_label} — CAM overlay", fontsize=10)
    ax.axis("off")
    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    plt.tight_layout(pad=0)
    plt.savefig(save_path, bbox_inches="tight", pad_inches=0, dpi=100)
    plt.close()
    print(f"      [vis] Saved CAM heatmap → {save_path}")


def save_roi_json(
    patient_id: str,
    coor_l_img: tuple[int, int] | None,
    coor_r_img: tuple[int, int] | None,
    asymmetry: float,
    status: str,
    mapped_from_l: str | None,
    mapped_from_r: str | None,
    save_path: str,
) -> None:
    """
    Build and save an ROI annotation JSON for the patient.

    Args:
        coor_l_img: (x, y) image-space coords for L-MLO, or None.
        coor_r_img: (x, y) image-space coords for R-MLO, or None.
        asymmetry: asymmetry score (1 - min SSIM).
        status: one of "both_valid", "l_only_valid", "r_only_valid", "none_valid".
        mapped_from_l: if L side was mirrored from R, "R-MLO"; else None.
        mapped_from_r: if R side was mirrored from L, "L-MLO"; else None.
        save_path: destination .json path.
    """
    views: dict[str, dict] = {}

    if coor_l_img is not None:
        lx, ly = coor_l_img
        entry: dict = {"x": lx, "y": ly, "width": _CROP_SIZE, "height": _CROP_SIZE}
        if mapped_from_l is not None:
            entry["mapped_from"] = mapped_from_l
        views["L-MLO"] = entry

    if coor_r_img is not None:
        rx, ry = coor_r_img
        entry = {"x": rx, "y": ry, "width": _CROP_SIZE, "height": _CROP_SIZE}
        if mapped_from_r is not None:
            entry["mapped_from"] = mapped_from_r
        views["R-MLO"] = entry

    roi_data: dict = {
        "patient_id": patient_id,
        "views": views,
        "asymmetry_score": round(asymmetry, 4),
        "status": status,
    }

    with open(save_path, "w") as f:
        json.dump(roi_data, f, indent=2)
    print(f"      [vis] Saved ROI JSON → {save_path}")


def save_roi_overlay(
    original_img_path: str,
    x: int,
    y: int,
    view_label: str,
    asymmetry: float,
    save_path: str,
    mapped: bool = False,
) -> None:
    """
    Draw an ROI bounding box on the original mammogram and save as PNG.

    Args:
        original_img_path: path to the original JPEG for this view.
        x, y: top-left corner of the 128×128 ROI in image-pixel space.
        view_label: e.g. "L-MLO" or "R-MLO" (for the title).
        asymmetry: asymmetry score for the ROI (shown in title).
        save_path: destination PNG path.
        mapped: if True, the ROI was mirrored from the contralateral side
                and is drawn in blue instead of green.
    """
    import matplotlib.pyplot as plt
    import matplotlib.patches as patches

    # Load original grayscale image
    orig = Image.open(original_img_path).convert("L")
    orig_np = np.array(orig, dtype=np.float32) / 255.0

    fig, ax = plt.subplots(figsize=(6, 6), dpi=100)
    ax.imshow(orig_np, cmap="gray", vmin=0, vmax=1)

    if mapped:
        # Blue — mirrored from the other side
        fill_color = (0, 0, 1, 0.3)
        outline_color = (0, 0, 1, 1.0)
        title_suffix = " (mapped)"
    else:
        # Green — original model output
        fill_color = (0, 1, 0, 0.3)
        outline_color = (0, 1, 0, 1.0)
        title_suffix = ""

    rect_fill = patches.Rectangle(
        (x, y), _CROP_SIZE, _CROP_SIZE,
        linewidth=0,
        edgecolor=None,
        facecolor=fill_color,
    )
    rect_outline = patches.Rectangle(
        (x, y), _CROP_SIZE, _CROP_SIZE,
        linewidth=2,
        edgecolor=outline_color,
        facecolor="none",
    )
    ax.add_patch(rect_fill)
    ax.add_patch(rect_outline)

    ax.set_title(
        f"{view_label} — ROI (asymmetry={asymmetry:.4f}){title_suffix}",
        fontsize=10,
    )
    ax.axis("off")
    plt.tight_layout(pad=0)
    plt.savefig(save_path, bbox_inches="tight", pad_inches=0, dpi=100)
    plt.close()
    print(f"      [vis] Saved ROI overlay → {save_path}")


# ──────────────────────────────────────────────
# Model loading
# ──────────────────────────────────────────────

def load_models(use_cam_wrapper: bool = True) -> tuple[DFFDG, GMIC | GMICWithCAM]:
    """Load both models, transfer to device, set eval mode."""
    print(f"[INFO] Using device: {DEVICE}")

    # ── DFFDG ──
    print(f"[INFO] Loading DFFDG from {DFFDG_WEIGHTS} ...")
    dffdg = DFFDG(pretrained=True, num_classes=2)
    state_d = torch.load(DFFDG_WEIGHTS, map_location="cpu")
    if isinstance(state_d, dict) and "model_state_dict" in state_d:
        state_d = state_d["model_state_dict"]
    dffdg.load_state_dict(state_d, strict=False)
    dffdg.to(DEVICE)
    dffdg.eval()
    print(f"[INFO] DFFDG loaded ({sum(p.numel() for p in dffdg.parameters()):,} params)")

    # ── LAS-GAM ──
    model_cls = GMICWithCAM if use_cam_wrapper else GMIC
    print(f"[INFO] Loading LAS-GAM ({model_cls.__name__}) from {LASGAM_WEIGHTS} ...")
    lasgam = model_cls(input_channels=3)
    state_l = torch.load(LASGAM_WEIGHTS, map_location="cpu")
    if isinstance(state_l, dict) and "model_state_dict" in state_l:
        state_l = state_l["model_state_dict"]
    lasgam.load_state_dict(state_l, strict=False)
    lasgam.to(DEVICE)
    lasgam.eval()
    print(f"[INFO] LAS-GAM loaded ({sum(p.numel() for p in lasgam.parameters()):,} params)")

    return dffdg, lasgam


# ──────────────────────────────────────────────
# Patient discovery
# ──────────────────────────────────────────────

def discover_patients(data_root: str, max_patients: int | None = None) -> list[dict]:
    """
    Scan the data directory and build a list of patient records.

    Each record:
        patient_id : str
        label      : int   (0 = benign, 1 = malignant)
        views      : dict  {view_name: file_path}  for the 4 standard views
    """
    patients: list[dict] = []

    for label_name, label_int in [("benign", 0), ("malignant", 1)]:
        label_dir = os.path.join(data_root, label_name)
        if not os.path.isdir(label_dir):
            continue
        pids = sorted(os.listdir(label_dir))
        for pid in pids:
            patient_dir = os.path.join(label_dir, pid)
            if not os.path.isdir(patient_dir):
                continue

            views: dict[str, str] = {}
            for fname in os.listdir(patient_dir):
                if not fname.lower().endswith(".jpg"):
                    continue
                match = VIEW_PATTERN.search(fname)
                if match:
                    tag = match.group(1).upper()
                    canonical = VIEW_TAG_MAP.get(tag)
                    if canonical:
                        views[canonical] = os.path.join(patient_dir, fname)

            if all(v in views for v in VIEW_ORDER):
                patients.append({
                    "patient_id": pid,
                    "label": label_int,
                    "label_name": label_name,
                    "views": views,
                })

    print(f"[INFO] Discovered {len(patients)} patients with complete 4-view sets"
          f" ({sum(1 for p in patients if p['label']==0)} benign,"
          f" {sum(1 for p in patients if p['label']==1)} malignant)")

    if max_patients is not None and max_patients < len(patients):
        random.seed(42)
        random.shuffle(patients)
        patients = patients[:max_patients]
        benign_n = sum(1 for p in patients if p['label'] == 0)
        malig_n = sum(1 for p in patients if p['label'] == 1)
        print(f"[INFO] Randomly sampled {max_patients} patients ({benign_n} benign, {malig_n} malignant)")

    return patients


# ──────────────────────────────────────────────
# Stage 1: DFFDG
# ──────────────────────────────────────────────

@torch.no_grad()
def run_stage1_dffdg(dffdg: DFFDG, view_paths: dict[str, str]) -> float:
    """
    Run DFFDG inference on each view individually.

    Returns: average malignant probability across 4 views.
    """
    probs = []
    for view_name in VIEW_ORDER:
        path = view_paths[view_name]
        img = Image.open(path).convert("RGB")
        img_t = dffdg_transform(img).unsqueeze(0).to(DEVICE)  # [1, 3, 224, 224]

        out = dffdg(img_t)
        logits = out["logits"]
        p = torch.softmax(logits, dim=1)[0, 1].item()
        probs.append(p)

    return float(np.mean(probs))


# ──────────────────────────────────────────────
# Stage 2: LAS-GAM
# ──────────────────────────────────────────────

@torch.no_grad()
def run_stage2_lasgam(
    lasgam: GMIC | GMICWithCAM,
    view_paths: dict[str, str],
    patient_id: str | None = None,
    save_vis: bool = False,
) -> dict:
    """
    Run LAS-GAM inference on all 4 views stacked as [1, 4, 3, 600, 600].

    When save_vis=True and a GMICWithCAM instance is used, also writes
    CAM heatmap PNGs and an ROI annotation JSON to OUTPUT_DIR.

    Returns dict with all output heads.
    """
    view_tensors = []
    for view_name in VIEW_ORDER:
        path = view_paths[view_name]
        img = Image.open(path).convert("RGB")
        img_t = lasgam_transform(img)  # [3, 600, 600]
        view_tensors.append(img_t)

    four_view = torch.stack(view_tensors, dim=0).unsqueeze(0).to(DEVICE)  # [1, 4, 3, 600, 600]

    output_fusion, output_local, output_global, cam_final, concat_fusion = lasgam(four_view)

    fusion_prob = float(torch.softmax(output_fusion, dim=1)[0, 1].item())
    local_prob = float(torch.softmax(output_local, dim=1)[0, 1].item())
    global_prob = float(torch.softmax(output_global, dim=1)[0, 1].item())
    cam_prob = float(torch.softmax(cam_final, dim=1)[0, 1].item())

    result = {
        "lasgam_score": fusion_prob,
        "lasgam_pred": int(torch.argmax(output_fusion, dim=1).item()),
        "lasgam_local_score": local_prob,
        "lasgam_global_score": global_prob,
        "cam_score": cam_prob,
    }

    # ── Save visualisations when requested ──
    if save_vis and isinstance(lasgam, GMICWithCAM) and patient_id is not None:
        _ensure_output_dirs()

        # CAM heatmaps for both MLO views
        for side, cam_t, view_tag in [
            ("L-MLO", lasgam._cam_l_sig, "L-MLO"),
            ("R-MLO", lasgam._cam_r_sig, "R-MLO"),
        ]:
            cam_path = os.path.join(OUTPUT_DIR, "cam", f"{patient_id}_{view_tag}_cam.png")
            save_cam_heatmap(
                cam_sig=cam_t,
                original_img_path=view_paths[view_tag],
                save_path=cam_path,
                view_label=view_tag,
            )

        # Compute asymmetry score once for all overlay titles
        _midx = int(lasgam._min_ssim_idx[0].item())
        _min_ssim = float(lasgam._ssim_scores[0, _midx].item())
        _asymmetry = 1.0 - _min_ssim

        # ── Breast mask filtering ──
        mask_l = create_breast_mask(view_paths["L-MLO"])
        mask_r = create_breast_mask(view_paths["R-MLO"])
        roi_filtered = filter_and_align_rois(
            mask_l, mask_r, lasgam._coor_l, lasgam._coor_r,
        )
        filt_status = roi_filtered["status"]

        # ── ROI annotation JSON (with mask status) ──
        if filt_status == "none_valid":
            print(f"      [vis] ROI skipped (both outside breast) for {patient_id}")
            # Still save a minimal JSON documenting the skip
            skip_roi_path = os.path.join(OUTPUT_DIR, "roi", f"{patient_id}_roi.json")
            skip_data = {
                "patient_id": patient_id,
                "views": {},
                "asymmetry_score": round(_asymmetry, 4),
                "status": "none_valid",
            }
            with open(skip_roi_path, "w") as f:
                json.dump(skip_data, f, indent=2)
            print(f"      [vis] Saved ROI JSON → {skip_roi_path}")
        else:
            # Determine mapped_from for each side
            mapped_from_l = "R-MLO" if roi_filtered["mapped_l"] else None
            mapped_from_r = "L-MLO" if roi_filtered["mapped_r"] else None

            roi_path = os.path.join(OUTPUT_DIR, "roi", f"{patient_id}_roi.json")
            save_roi_json(
                patient_id=patient_id,
                coor_l_img=roi_filtered["coor_l"],
                coor_r_img=roi_filtered["coor_r"],
                asymmetry=_asymmetry,
                status=filt_status,
                mapped_from_l=mapped_from_l,
                mapped_from_r=mapped_from_r,
                save_path=roi_path,
            )

            # ROI overlay images with mask-based colors
            for view_tag, coor_key, mapped_key in [
                ("L-MLO", "coor_l", "mapped_l"),
                ("R-MLO", "coor_r", "mapped_r"),
            ]:
                coords = roi_filtered[coor_key]
                if coords is None:
                    continue
                ox, oy = coords
                mapped_flag = roi_filtered[mapped_key]
                overlay_path = os.path.join(
                    OUTPUT_DIR, "roi", f"{patient_id}_{view_tag}_roi_overlay.png"
                )
                save_roi_overlay(
                    original_img_path=view_paths[view_tag],
                    x=ox,
                    y=oy,
                    view_label=view_tag,
                    asymmetry=_asymmetry,
                    save_path=overlay_path,
                    mapped=mapped_flag,
                )

        # Add visualisation metadata to result (for per-patient logging)
        result["cam_saved"] = True
        result["roi_saved"] = filt_status != "none_valid"

    return result


# ──────────────────────────────────────────────
# Metrics
# ──────────────────────────────────────────────

def compute_metrics(results: list[dict]) -> dict:
    """Compute AUC and accuracy for both stages."""
    labels = np.array([r["label"] for r in results])

    metrics = {}

    for prefix, score_key in [
        ("dffdg", "dffdg_score"),
        ("lasgam", "lasgam_score"),
        ("lasgam_local", "lasgam_local_score"),
        ("lasgam_global", "lasgam_global_score"),
        ("cam", "cam_score"),
    ]:
        scores = np.array([r[score_key] for r in results])
        preds = (scores >= 0.5).astype(int)
        try:
            if len(np.unique(labels)) > 1:
                auc_val = float(roc_auc_score(labels, scores))
            else:
                auc_val = float("nan")
        except Exception:
            auc_val = float("nan")
        acc = float(accuracy_score(labels, preds))
        metrics[f"{prefix}_auc"] = auc_val
        metrics[f"{prefix}_acc"] = acc

    return metrics


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="2-stage cascade inference for mammogram diagnosis"
    )
    parser.add_argument("--max-patients", type=int, default=None,
                        help="Limit inference to N patients (for testing)")
    parser.add_argument("--save-visualizations", action="store_true",
                        help="Save CAM heatmaps and ROI annotations to disk")
    args = parser.parse_args()

    # ── 1. Load models ──
    # When visualisations are needed, use the wrapper that captures intermediates
    dffdg, lasgam = load_models(use_cam_wrapper=args.save_visualizations)

    # ── 2. Discover patients ──
    patients = discover_patients(DATA_ROOT, max_patients=args.max_patients)

    if not patients:
        print("[ERROR] No patients found. Check DATA_ROOT path.")
        sys.exit(1)

    # ── 3. Run inference ──
    results: list[dict] = []
    print(f"\n{'='*110}")
    header = (f"{'Patient':>8}  {'GT':>5}  {'DFFDG Scr':>10}  {'DFFDG Pred':>10}  "
              f"{'LAS-GAM Scr':>11}  {'LAS-GAM Pred':>12}  "
              f"{'Local':>7}  {'Global':>8}  {'CAM':>7}")
    print(header)
    print(f"{'-'*110}")

    for i, pt in enumerate(patients):
        pid = pt["patient_id"]
        label = pt["label"]

        # Stage 1
        dffdg_score = run_stage1_dffdg(dffdg, pt["views"])
        dffdg_pred = 1 if dffdg_score >= 0.5 else 0

        # Stage 2
        lasgam_out = run_stage2_lasgam(
            lasgam,
            pt["views"],
            patient_id=pid,
            save_vis=args.save_visualizations,
        )

        record = {
            "patient_id": pid,
            "label": label,
            "label_name": pt["label_name"],
            "dffdg_score": dffdg_score,
            "dffdg_pred": dffdg_pred,
            **lasgam_out,
        }
        results.append(record)

        # Per-row output
        vis_flag = ""
        if args.save_visualizations and lasgam_out.get("cam_saved"):
            if lasgam_out.get("roi_saved"):
                vis_flag = "  ✓CAM+ROI"
            else:
                vis_flag = "  ✓CAM ROI:skip"
        print(f"{pid:>8}  {label:>5}  {dffdg_score:>10.4f}  {dffdg_pred:>10}  "
              f"{lasgam_out['lasgam_score']:>11.4f}  {lasgam_out['lasgam_pred']:>12}  "
              f"{lasgam_out['lasgam_local_score']:>7.4f}  {lasgam_out['lasgam_global_score']:>8.4f}  "
              f"{lasgam_out['cam_score']:>7.4f}{vis_flag}")

    # ── 4. Summary metrics ──
    print(f"\n{'='*110}")
    metrics = compute_metrics(results)

    print(f"\n{'─'*60}")
    print(f"{'Model':<25}  {'AUC':>8}  {'Accuracy':>10}")
    print(f"{'─'*60}")
    print(f"{'DFFDG (Stage 1)':<25}  {metrics['dffdg_auc']:>8.4f}  {metrics['dffdg_acc']:>10.4f}")
    print(f"{'LAS-GAM fusion (Stage 2)':<25}  {metrics['lasgam_auc']:>8.4f}  {metrics['lasgam_acc']:>10.4f}")
    print(f"{'LAS-GAM local':<25}  {metrics['lasgam_local_auc']:>8.4f}  {metrics['lasgam_local_acc']:>10.4f}")
    print(f"{'LAS-GAM global':<25}  {metrics['lasgam_global_auc']:>8.4f}  {metrics['lasgam_global_acc']:>10.4f}")
    print(f"{'CAM-based':<25}  {metrics['cam_auc']:>8.4f}  {metrics['cam_acc']:>10.4f}")
    print(f"{'─'*60}")
    print(f"Total patients: {len(results)}")

    if args.save_visualizations:
        print(f"CAM heatmaps:   {OUTPUT_DIR}/cam/")
        print(f"ROI JSONs:      {OUTPUT_DIR}/roi/")
        print(f"ROI overlays:   {OUTPUT_DIR}/roi/")

    print(f"{'='*110}")


if __name__ == "__main__":
    main()
