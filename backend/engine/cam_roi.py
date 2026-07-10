from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image


class CAMExtractor:
    """Extract, upsample, and render CAM heatmaps from LAS-GAM output."""

    @staticmethod
    def upsample_cam(
        cam: np.ndarray,
        target_size: Tuple[int, int] = (600, 600),
    ) -> np.ndarray:
        """Upsample a [19, 19] CAM to [H, W] using bilinear interpolation.

        Args:
            cam: [19, 19] numpy array — sigmoid CAM heatmap.
            target_size: (H, W) output size, default (600, 600).

        Returns:
            [H, W] numpy array — upsampled heatmap.
        """
        t = torch.from_numpy(cam).float().unsqueeze(0).unsqueeze(0)  # [1, 1, 19, 19]
        up = F.interpolate(t, size=target_size, mode="bilinear", align_corners=False)
        return up[0, 0].numpy()  # [H, W]

    @staticmethod
    def create_breast_mask(image: Image.Image, threshold: int = 20) -> np.ndarray:
        """Create a binary breast tissue mask from a grayscale mammogram.

        Breast tissue is bright against a near-black background. Uses a fixed
        threshold (Otsu not used here because we avoid skimage dependency in
        the backend engine layer).

        Args:
            image: PIL.Image — original mammogram (any mode).
            threshold: pixel intensity threshold (0–255).

        Returns:
            [H, W] bool array — True where breast tissue is present.
        """
        arr = np.array(image.convert("L"), dtype=np.uint8)
        return arr > threshold

    @staticmethod
    def render_heatmap(
        image: Image.Image,
        cam: np.ndarray,
        alpha: float = 0.5,
    ) -> Image.Image:
        """Overlay a CAM heatmap onto the original mammogram.

        Args:
            image: PIL.Image — original mammogram.
            cam: [19, 19] numpy array — sigmoid CAM.
            alpha: overlay opacity (0 = fully transparent, 1 = fully opaque).

        Returns:
            RGBA PIL.Image — rendered heatmap overlay.
        """
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        orig = np.array(image.convert("L"), dtype=np.float32) / 255.0
        cam_up = CAMExtractor.upsample_cam(cam)

        fig, ax = plt.subplots(figsize=(6, 6), dpi=100)
        ax.imshow(orig, cmap="gray", vmin=0, vmax=1)
        ax.imshow(cam_up, cmap="jet", alpha=alpha, vmin=0, vmax=np.max(cam_up))
        ax.axis("off")
        fig.tight_layout(pad=0)
        fig.canvas.draw()

        rgba = np.array(fig.canvas.renderer.buffer_rgba())
        plt.close(fig)
        return Image.fromarray(rgba)


class ROIProcessor:
    """Process and validate ROI coordinates from LAS-GAM output.

    ROI coordinates come from LAS-GAM in feature-map space (0–18) and must be
    converted to image-pixel space (0–599), then validated against the breast
    tissue mask to ensure at least 50% of the ROI overlaps with breast tissue.
    """

    CROP_SIZE = 128

    @staticmethod
    def is_in_breast(mask: np.ndarray, x: int, y: int) -> bool:
        """Check whether a 128×128 ROI at (x, y) is >= 50% within breast tissue.

        Args:
            mask: [H, W] bool breast mask.
            x, y: top-left corner of ROI in image-pixel space.

        Returns:
            True if >= 50% of the (clamped) ROI area is inside the breast mask.
        """
        h, w = mask.shape
        x1 = max(0, x)
        y1 = max(0, y)
        x2 = min(w, x + ROIProcessor.CROP_SIZE)
        y2 = min(h, y + ROIProcessor.CROP_SIZE)

        if x2 <= x1 or y2 <= y1:
            return False

        roi_region = mask[y1:y2, x1:x2]
        return float(np.sum(roi_region)) / roi_region.size >= 0.5

    @staticmethod
    def filter_rois(
        roi_coords: Dict[str, Tuple[int, int]],
        images: Dict[str, Image.Image],
    ) -> dict:
        """Validate ROI coordinates against breast masks and mirror when needed.

        When one side's ROI falls outside breast tissue, the valid side's
        coordinates are mirrored. Returns lesion-ready bounding-box dicts.

        Args:
            roi_coords: {"L-MLO": (y, x), "R-MLO": (y, x)} in image-pixel space.
            images: {"L-MLO": PIL.Image, "R-MLO": PIL.Image, ...}

        Returns:
            status: "both_valid" | "l_only_valid" | "r_only_valid" | "none_valid"
            L-MLO:  {"x": int, "y": int, "width": 128, "height": 128} or None
            R-MLO:  {"x": int, "y": int, "width": 128, "height": 128} or None

            When a side is mapped from the other, a "mapped_from" key is added.
        """
        mask_l = CAMExtractor.create_breast_mask(images["L-MLO"])
        mask_r = CAMExtractor.create_breast_mask(images["R-MLO"])

        ly, lx = roi_coords["L-MLO"]
        ry, rx = roi_coords["R-MLO"]

        l_valid = ROIProcessor.is_in_breast(mask_l, lx, ly)
        r_valid = ROIProcessor.is_in_breast(mask_r, rx, ry)

        result: dict = {"status": ""}

        if l_valid and r_valid:
            result["status"] = "both_valid"
            result["L-MLO"] = {"x": lx, "y": ly, "width": 128, "height": 128}
            result["R-MLO"] = {"x": rx, "y": ry, "width": 128, "height": 128}
        elif l_valid:
            result["status"] = "l_only_valid"
            result["L-MLO"] = {"x": lx, "y": ly, "width": 128, "height": 128}
            result["R-MLO"] = {
                "x": lx, "y": ly, "width": 128, "height": 128,
                "mapped_from": "L-MLO",
            }
        elif r_valid:
            result["status"] = "r_only_valid"
            result["L-MLO"] = {
                "x": rx, "y": ry, "width": 128, "height": 128,
                "mapped_from": "R-MLO",
            }
            result["R-MLO"] = {"x": rx, "y": ry, "width": 128, "height": 128}
        else:
            result["status"] = "none_valid"
            result["L-MLO"] = None
            result["R-MLO"] = None

        return result
