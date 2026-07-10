"""Image conversion utilities — DICOM pixel extraction and PIL conversion."""
from __future__ import annotations

import io
import logging
from typing import Optional

import numpy as np
from PIL import Image as PILImage

logger = logging.getLogger(__name__)


def bytes_to_pil(data: bytes, filename: str = "") -> PILImage.Image:
    """Convert raw file bytes (DICOM, JPEG, PNG) to a PIL Image.

    For DICOM: uses pydicom to extract pixel array, with a raw-bytes
    fallback for INbreast-style compressed data where pixel_array fails.
    For JPEG/PNG: opens directly with PIL.

    Returns a PIL ``Image`` in ``L`` (grayscale) mode.
    """
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    is_dicom = ext in ("dcm", "dicom", "")

    if is_dicom:
        try:
            import pydicom

            ds = pydicom.dcmread(io.BytesIO(data), force=True)
            try:
                arr = ds.pixel_array
            except Exception:
                rows = getattr(ds, "Rows", None)
                cols = getattr(ds, "Columns", None)
                samples = getattr(ds, "SamplesPerPixel", 1)
                bits = getattr(ds, "BitsAllocated", 16) or getattr(ds, "BitsStored", 16)
                raw = ds.PixelData
                if rows and cols and raw:
                    dtype = np.uint16 if bits > 8 else np.uint8
                    arr = np.frombuffer(raw, dtype=dtype)
                    expected = int(rows) * int(cols) * int(samples)
                    if arr.size >= expected:
                        arr = arr[:expected].reshape((int(rows), int(cols)))
                    else:
                        padded = np.zeros(expected, dtype=dtype)
                        padded[:arr.size] = arr
                        arr = padded.reshape((int(rows), int(cols)))
                else:
                    raise

            arr = np.asarray(arr, dtype=np.float64)
            if arr.ndim == 3 and arr.shape[2] == 1:
                arr = arr[:, :, 0]
            lo, hi = arr.min(), arr.max()
            if hi > lo:
                arr = (arr - lo) / (hi - lo) * 255.0
            arr = arr.astype(np.uint8)
            return PILImage.fromarray(arr, mode="L")
        except Exception as exc:
            logger.debug("DICOM pixel extraction failed for %s: %s", filename, exc)

    # Fallback: try PIL directly (JPEG, PNG, or uncompressed DICOM)
    return PILImage.open(io.BytesIO(data)).convert("L")
