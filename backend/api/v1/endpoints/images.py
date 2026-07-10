"""Image endpoints — DICOM download, metadata retrieval, rendering, and CAM data."""
from __future__ import annotations

import io
import logging
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from PIL import Image as PILImage, ImageDraw
from sqlalchemy import select

from backend.api.dependencies import DBSession
from backend.models.diagnosis import Diagnosis
from backend.models.annotation import Annotation
from backend.schemas.image import ImageResponse
from backend.services.storage import storage
from backend.services.study_service import get_image
from backend.utils.image_utils import bytes_to_pil

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{image_id}/dicom")
async def download_dicom(
    image_id: str,
    db: DBSession,
) -> StreamingResponse:
    """Download the original DICOM file for a stored image.

    Returns a streaming response with ``application/dicom`` content type.
    ``404`` if the image does not exist.
    """
    image = await get_image(db, image_id)
    if not image:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image {image_id} not found",
        )

    data = await storage.download(image.storage_path)

    return StreamingResponse(
        iter([data]),
        media_type="application/dicom",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{image.original_filename or "image.dcm"}"'
            ),
            "Content-Length": str(len(data)),
        },
    )


@router.get("/{image_id}/info", response_model=ImageResponse)
async def get_image_info(
    image_id: str,
    db: DBSession,
) -> ImageResponse:
    """Return metadata for a specific image.

    Returns all stored ``Image`` columns (view, dimensions, laterality,
    storage path, etc.).  ``404`` if the image does not exist.
    """
    image = await get_image(db, image_id)
    if not image:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image {image_id} not found",
        )

    return ImageResponse.model_validate(image)


@router.get("/{image_id}/render")
async def render_image(
    image_id: str,
    db: DBSession,
    overlays: str = Query(
        "",
        description=(
            "Comma-separated list of overlays: \"heatmap\", \"annotations\","
            " \"measurements\""
        ),
    ),
) -> StreamingResponse:
    """Server-side rendered image with overlays.

    Downloads the original DICOM / image from object storage, applies
    requested overlay layers, and returns a PNG.

    Query parameters:
    - **overlays**: comma-separated — ``heatmap``, ``annotations``,
      ``measurements``
    """
    image = await get_image(db, image_id)
    if not image:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image {image_id} not found",
        )

    # Download original image data and convert to PIL (handles DICOM + JPEG)
    data = await storage.download(image.storage_path)
    pil_img = bytes_to_pil(data, image.original_filename or "")

    # Render overlays
    overlays_set = set(o.strip().lower() for o in overlays.split(",") if o.strip())

    if "heatmap" in overlays_set:
        result = await db.execute(
            select(Diagnosis).where(Diagnosis.study_id == image.study_id)
        )
        diagnosis = result.scalar_one_or_none()
        if diagnosis and diagnosis.lesions_json:
            # Match lesions to this image's view
            view_lesions = [
                L for L in diagnosis.lesions_json
                if L.get("view") == image.view
            ]
            if view_lesions:
                pil_img = await _draw_heatmap(
                    pil_img, view_lesions, image.study_id, image.view,
                )

    if "annotations" in overlays_set:
        from backend.models.annotation import Annotation
        result = await db.execute(
            select(Annotation).where(
                Annotation.image_id == image_id,
                Annotation.status != "rejected",
            )
        )
        annotations = result.scalars().all()
        if annotations:
            pil_img = _draw_annotations(pil_img, annotations)

    # Convert to PNG bytes
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)

    return StreamingResponse(buf, media_type="image/png")


@router.get("/{image_id}/cam-data")
async def get_cam_data(
    image_id: str,
    db: DBSession,
) -> Dict[str, Any]:
    """Return raw CAM heatmap data for client-side rendering.

    Returns the 19×19 sigmoid CAM values, image dimensions, ROI centre in
    pixel-space, asymmetry score, full SSIM per-patch distribution, and
    per-view DFFDG scores.  Returns ``404`` if the image or its diagnosis
    does not exist, or if Stage 2 data is not available.

    Example response::

        {
            "cam": {"L-MLO": [[float]], "R-MLO": [[float]]},
            "image_size": [600, 600],
            "roi_coords": {"L-MLO": [y, x], "R-MLO": [y, x]},
            "asymmetry_score": 0.123,
            "ssim_scores": {"scores": [float, ...], "patch_count": int},
            "dffdg_scores": {"L-CC": 0.01, "L-MLO": 0.02, "R-CC": 0.01, "R-MLO": 0.03}
        }
    """
    # 1. Look up the image, get study_id and view
    image = await get_image(db, image_id)
    if not image:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image {image_id} not found",
        )

    # 2. Get the Diagnosis for this study
    result = await db.execute(
        select(Diagnosis).where(Diagnosis.study_id == image.study_id)
    )
    diagnosis = result.scalar_one_or_none()
    if not diagnosis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No diagnosis found for study {image.study_id}",
        )

    # 3. Extract data from stage2_raw (if available)
    stage2_raw = diagnosis.stage2_raw
    if not stage2_raw:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stage 2 raw data not available (study may not have been escalated)",
        )

    # 4. Build response
    # Cam heatmaps for both MLO views
    cam_heatmaps: Dict[str, List[List[float]]] = stage2_raw.get("cam_heatmaps", {})

    # Image size (from the image record)
    img_width = image.width or 600
    img_height = image.height or 600

    # ROI coordinates in feature-map space (0–18)
    roi_coords: Dict[str, List[int]] = stage2_raw.get("roi_coords", {})

    # Asymmetry score
    asymmetry_score: float = stage2_raw.get("asymmetry_score", 0.0)

    # SSIM per-patch distribution
    ssim_raw = stage2_raw.get("ssim_scores", [])
    ssim_scores: Dict[str, Any] = {
        "scores": ssim_raw if isinstance(ssim_raw, list) else [],
        "patch_count": len(ssim_raw) if isinstance(ssim_raw, list) else 0,
    }

    # Per-view DFFDG scores from stage1_per_view
    stage1_per_view = diagnosis.stage1_per_view or {}
    dffdg_scores: Dict[str, float] = {
        "L-CC": stage1_per_view.get("L-CC", 0.0),
        "L-MLO": stage1_per_view.get("L-MLO", 0.0),
        "R-CC": stage1_per_view.get("R-CC", 0.0),
        "R-MLO": stage1_per_view.get("R-MLO", 0.0),
    }

    return {
        "cam": cam_heatmaps,
        "image_size": [img_width, img_height],
        "roi_coords": roi_coords,
        "asymmetry_score": asymmetry_score,
        "ssim_scores": ssim_scores,
        "dffdg_scores": dffdg_scores,
    }


# ── Overlay drawing helpers ───────────────────────────────────────────

# Suspicion → colour mapping
_SUSPICION_COLORS = {
    "low": (0, 200, 80, 60),      # green, semi-transparent
    "moderate": (255, 200, 0, 60), # amber
    "high": (255, 60, 60, 80),    # red
}
_DEFAULT_COLOR = (60, 120, 255, 50)  # blue fallback

_BORDER_COLORS = {
    "low": (0, 160, 60),
    "moderate": (220, 160, 0),
    "high": (220, 40, 40),
}
_DEFAULT_BORDER = (60, 100, 220)


async def _draw_heatmap(
    pil_img: PILImage.Image,
    lesions: list,
    study_id: str,
    view: str,
) -> PILImage.Image:
    """Overlay CAM heatmap from storage, falling back to rectangle markers.

    Attempts to load a pre-rendered CAM heatmap (``heatmaps/{study_id}/{view}_cam.png``)
    and a breast tissue mask (``masks/{study_id}/{view}_mask.png``) from object
    storage.  When either is missing, falls back to simple semi-transparent
    rectangles around each lesion bounding box.
    """
    # ── Try loading CAM heatmap from storage ────────────────────────
    try:
        cam_key = f"heatmaps/{study_id}/{view}_cam.png"
        cam_data = await storage.download(cam_key)

        heatmap_overlay = PILImage.open(io.BytesIO(cam_data)).convert("RGBA")

        # Apply breast mask to clip overlay to breast-only areas
        try:
            mask_key = f"masks/{study_id}/{view}_mask.png"
            mask_data = await storage.download(mask_key)
            mask_img = PILImage.open(io.BytesIO(mask_data)).convert("L")
            mask_arr = np.array(mask_img) > 128  # binary
            r, g, b, a = heatmap_overlay.split()
            a_arr = np.array(a).astype(float)
            a_arr[~mask_arr] = 0
            masked_a = PILImage.fromarray(a_arr.astype(np.uint8))
            heatmap_overlay = PILImage.merge("RGBA", (r, g, b, masked_a))
        except Exception:
            # Mask not available — use overlay as-is
            pass

        # Resize heatmap to match original image dimensions if needed
        if heatmap_overlay.size != pil_img.size:
            heatmap_overlay = heatmap_overlay.resize(
                pil_img.size, PILImage.Resampling.LANCZOS,
            )

        img = pil_img.convert("RGBA")
        result = PILImage.alpha_composite(img, heatmap_overlay)
        return result.convert("RGB")
    except Exception:
        logger.debug(
            "CAM heatmap not found for %s/%s, using rectangle fallback",
            study_id, view,
        )

    # ── Fallback: rectangle-based heatmap ───────────────────────────
    img = pil_img.convert("RGBA")
    overlay = PILImage.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for lesion in lesions:
        bbox = lesion.get("bbox", {})
        if not bbox:
            continue
        x = int(bbox.get("x", 0))
        y = int(bbox.get("y", 0))
        w = int(bbox.get("width", bbox.get("w", 64)))
        h = int(bbox.get("height", bbox.get("h", 64)))

        suspicion = lesion.get("suspicion", "")
        fill = _SUSPICION_COLORS.get(suspicion, _DEFAULT_COLOR)
        border = _BORDER_COLORS.get(suspicion, _DEFAULT_BORDER)

        # Filled semi-transparent rectangle
        draw.rectangle([x, y, x + w, y + h], fill=fill, outline=border, width=2)

        # Label: BI-RADS + confidence
        birads = lesion.get("birads", "")
        conf = lesion.get("confidence", 0)
        label = f"BI-RADS {birads}" + (f" ({conf:.0%})" if conf else "")
        draw.text((x + 3, max(y - 14, 0)), label, fill=border)

    return PILImage.alpha_composite(img, overlay).convert("RGB")


def _draw_annotations(pil_img: PILImage.Image, annotations: list) -> PILImage.Image:
    """Overlay doctor/AI annotation markers on the image."""
    img = pil_img.convert("RGBA")
    overlay = PILImage.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for ann in annotations:
        coords = ann.coordinates or {}
        color = _BORDER_COLORS.get(ann.suspicion_level or "", _DEFAULT_BORDER)
        fill = _SUSPICION_COLORS.get(ann.suspicion_level or "", _DEFAULT_COLOR)

        if ann.geometry_type == "bbox" and coords:
            x = int(coords.get("x", 0))
            y = int(coords.get("y", 0))
            w = int(coords.get("width", coords.get("w", 64)))
            h = int(coords.get("height", coords.get("h", 64)))
            draw.rectangle([x, y, x + w, y + h], fill=fill, outline=color, width=2)
            draw.text((x + 3, max(y - 14, 0)), ann.finding_type or "?", fill=color)

        elif ann.geometry_type == "polygon" and coords:
            pts = coords.get("points", [])
            if len(pts) >= 3:
                flat = [(int(p[0]), int(p[1])) for p in pts]
                draw.polygon(flat, fill=fill, outline=color)
                if flat:
                    draw.text((flat[0][0] + 3, max(flat[0][1] - 14, 0)),
                              ann.finding_type or "?", fill=color)

    return PILImage.alpha_composite(img, overlay).convert("RGB")
