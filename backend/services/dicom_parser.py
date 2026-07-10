from __future__ import annotations

import asyncio
import io
import logging
import os
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from backend.utils.compat import run_in_thread

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# Dataclass
# ──────────────────────────────────────────────


@dataclass
class DicomMetadata:
    """Normalised metadata extracted from a DICOM or image file.

    All fields default to None so callers can safely access any attribute
    without worrying about missing tags.
    """

    patient_id: Optional[str] = None
    patient_name: Optional[str] = None
    patient_birth_date: Optional[date] = None
    patient_sex: Optional[str] = None
    patient_age: Optional[str] = None
    study_instance_uid: Optional[str] = None
    study_date: Optional[date] = None
    study_description: Optional[str] = None
    series_instance_uid: Optional[str] = None
    modality: Optional[str] = None
    series_description: Optional[str] = None
    sop_instance_uid: Optional[str] = None
    instance_number: Optional[int] = None
    rows: Optional[int] = None
    columns: Optional[int] = None
    pixel_spacing: Optional[List[float]] = None
    bits_stored: Optional[int] = None
    window_center: Optional[float] = None
    window_width: Optional[float] = None
    laterality: Optional[str] = None
    view_position: Optional[str] = None
    transfer_syntax_uid: Optional[str] = None


# ──────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────


def _parse_dicom_date(value: object) -> Optional[date]:
    """Convert a DICOM DA string (YYYYMMDD) to a ``date``, or return None."""
    if value is None:
        return None
    s = str(value).strip()
    if not s or s == "0":
        return None
    try:
        if len(s) >= 8:
            return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except (ValueError, IndexError):
        logger.debug("Cannot parse DICOM date: %r", s)
    return None


def _get_str(ds: object, tag: str, default: Optional[str] = None) -> Optional[str]:
    """Safely extract a string tag from a pydicom Dataset."""
    val = getattr(ds, tag, None)
    if val is None:
        return default
    s = str(val).strip()
    return s if s else default


def _get_int(ds: object, tag: str, default: Optional[int] = None) -> Optional[int]:
    """Safely extract an integer tag."""
    val = getattr(ds, tag, None)
    if val is None:
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def _get_float(ds: object, tag: str, default: Optional[float] = None) -> Optional[float]:
    """Safely extract a float tag."""
    val = getattr(ds, tag, None)
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _get_float_list(ds: object, tag: str) -> Optional[List[float]]:
    """Safely extract a tag containing a list of floats (e.g. PixelSpacing)."""
    val = getattr(ds, tag, None)
    if val is None:
        return None
    try:
        return [float(v) for v in val]
    except (ValueError, TypeError):
        return None


def _get_laterality(ds: object) -> Optional[str]:
    """Determine breast laterality.

    Checks ImageLaterality first, then falls back to ViewPosition
    (which often starts with L or R).
    """
    laterality = _get_str(ds, "ImageLaterality")
    if laterality:
        return laterality.upper()[:1]

    view_pos = _get_str(ds, "ViewPosition", "")
    if view_pos and view_pos[0] in ("L", "R"):
        return view_pos[0]

    return None


def _get_view_position(ds: object) -> Optional[str]:
    """Extract standard mammography view (CC / MLO)."""
    vp = _get_str(ds, "ViewPosition")
    if vp is None:
        return None
    vp = vp.upper().strip()
    # Accept partial matches like "CC" or "MLO"
    if vp in ("CC", "MLO"):
        return vp
    # Some vendors embed laterality prefix, e.g. "LCC" or "RMLO"
    if len(vp) >= 2 and vp[-2:] in ("CC", "ML"):
        return vp[-2:] if vp[-2:] == "CC" else "MLO"
    return vp


# ──────────────────────────────────────────────
# DICOM parsing
# ──────────────────────────────────────────────


def _parse_dicom_dataset(raw_bytes: bytes) -> Tuple[DicomMetadata, Optional[np.ndarray]]:
    """Synchronous DICOM parsing – runs inside a thread executor."""
    import pydicom
    from pydicom.dataset import Dataset

    ds: Dataset = pydicom.dcmread(io.BytesIO(raw_bytes), force=True)

    meta = DicomMetadata(
        patient_id=_get_str(ds, "PatientID"),
        patient_name=_get_str(ds, "PatientName"),
        patient_birth_date=_parse_dicom_date(_get_str(ds, "PatientBirthDate")),
        patient_sex=_get_str(ds, "PatientSex"),
        patient_age=_get_str(ds, "PatientAge"),
        study_instance_uid=_get_str(ds, "StudyInstanceUID"),
        study_date=_parse_dicom_date(_get_str(ds, "StudyDate")),
        study_description=_get_str(ds, "StudyDescription"),
        series_instance_uid=_get_str(ds, "SeriesInstanceUID"),
        modality=_get_str(ds, "Modality"),
        series_description=_get_str(ds, "SeriesDescription"),
        sop_instance_uid=_get_str(ds, "SOPInstanceUID"),
        instance_number=_get_int(ds, "InstanceNumber"),
        rows=_get_int(ds, "Rows"),
        columns=_get_int(ds, "Columns"),
        pixel_spacing=_get_float_list(ds, "PixelSpacing"),
        bits_stored=_get_int(ds, "BitsStored"),
        window_center=_get_float(ds, "WindowCenter"),
        window_width=_get_float(ds, "WindowWidth"),
        laterality=_get_laterality(ds),
        view_position=_get_view_position(ds),
        transfer_syntax_uid=_get_str(ds, "file_meta", "TransferSyntaxUID"),
    )

    # Extract pixel array if present
    # NOTE: do NOT use hasattr() to check for pixel_array — hasattr triggers the
    # property getter which converts pixel data, and some files (e.g. INbreast
    # dataset) raise ValueError on conversion.  A simple try/except is safe.
    pixel_array: Optional[np.ndarray] = None
    try:
        arr = ds.pixel_array
        if arr is not None:
            pixel_array = arr
    except Exception as exc:
        logger.warning(
            "Failed to extract pixel array from %s: %s",
            getattr(ds, "SOPInstanceUID", "unknown"),
            exc,
        )

    return meta, pixel_array


def _parse_image_file(raw_bytes: bytes, filename: str) -> Tuple[DicomMetadata, Optional[bytes]]:
    """Parse a non-DICOM image file (JPEG/PNG) with PIL.

    Returns minimal metadata (dimensions only) and the original bytes unchanged.
    """
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        meta = DicomMetadata(
            rows=img.height,
            columns=img.width,
            bits_stored=8,
        )
        # Try to guess modality from filename context
        return meta, raw_bytes
    except Exception as exc:
        logger.warning("Cannot parse image %s: %s", filename, exc)
        return DicomMetadata(), None


# ──────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────


async def parse_dicom(
    raw_bytes: bytes, filename: str = ""
) -> Tuple[DicomMetadata, Optional[bytes]]:
    """Parse a DICOM or image file, returning extracted metadata and pixel bytes.

    Parameters
    ----------
    raw_bytes : bytes
        Raw file content.
    filename : str
        Original filename, used to detect format via extension.

    Returns
    -------
    (metadata, pixel_bytes)
        *metadata* – a :class:`DicomMetadata` dataclass with all extracted fields
        *pixel_bytes* – for DICOM: PNG-encoded preview of the pixel array (or None).
                        For JPEG/PNG: the original bytes as-is (suitable for preview).
    """
    ext = os.path.splitext(filename)[1].lower() if filename else ""
    is_dicom = ext in (".dcm", ".dicom") or not ext  # no extension → assume DICOM

    if is_dicom:
        meta, pixel_array = await run_in_thread(_parse_dicom_dataset, raw_bytes)
        if pixel_array is not None:
            preview = await extract_preview(pixel_array)
            return meta, preview
        return meta, None
    else:
        meta, pixel_bytes = await run_in_thread(_parse_image_file, raw_bytes, filename)
        return meta, pixel_bytes


async def extract_preview(
    pixel_array: np.ndarray, max_size: int = 512
) -> bytes:
    """Generate a PNG preview from a DICOM pixel array.

    The function:
    1. Normalises the pixel array to 0-255 (uint8) using min-max scaling.
    2. Resizes the image so the larger dimension is ``max_size`` pixels.
    3. Encodes as PNG and returns the bytes.

    Parameters
    ----------
    pixel_array : np.ndarray
        Raw DICOM pixel data (may be 12/16-bit grayscale).
    max_size : int
        Maximum pixel dimension for the output preview.

    Returns
    -------
    PNG-encoded ``bytes``.
    """

    def _render_preview(arr: np.ndarray, size: int) -> bytes:
        arr = np.asarray(arr, dtype=np.float64)

        # Squeeze single-channel dimension if needed
        if arr.ndim == 3 and arr.shape[2] == 1:
            arr = arr[:, :, 0]

        # Handle multi-frame: use middle frame
        if arr.ndim == 3:
            arr = arr[arr.shape[0] // 2, :, :]

        # Normalise to uint8
        lo, hi = arr.min(), arr.max()
        if hi > lo:
            arr = (arr - lo) / (hi - lo) * 255.0
        else:
            arr = np.zeros_like(arr)
        arr = arr.astype(np.uint8)

        img = Image.fromarray(arr, mode="L")

        # Resize while preserving aspect ratio
        w, h = img.size
        if max(w, h) > size:
            ratio = size / max(w, h)
            resample = getattr(Image, "LANCZOS", Image.Resampling.LANCZOS)
            img = img.resize(
                (int(w * ratio), int(h * ratio)), resample
            )

        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()

    return await run_in_thread(_render_preview, pixel_array, max_size)
