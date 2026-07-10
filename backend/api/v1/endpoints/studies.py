"""Study CRUD endpoints — upload, list, and detail."""
from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status

from backend.api.dependencies import DBSession
from backend.schemas.common import PaginatedResponse
from backend.schemas.study import StudyDetailResponse, StudyListItem, StudyUploadResponse
from backend.services.dicom_parser import parse_dicom
from backend.services.storage import storage
from backend.services.study_service import create_study, get_studies, get_study_detail, orm_to_dict

logger = logging.getLogger(__name__)

router = APIRouter()


# ── helpers ──────────────────────────────────────────────────────────


def _view_from_metadata(meta: Any, filename: str) -> str:
    """Determine standard mammography view (*L-CC*, *R-MLO*, …).

    Priority:
    1. DICOM ``ViewPosition`` (0x0018,0x5101) + ``ImageLaterality`` (0x0020,0x0062)
    2. Parse the filename for ``L``/``R`` and ``CC``/``MLO`` substrings.
    3. ``400`` – cannot determine.
    """
    laterality = getattr(meta, "laterality", None)   # "L" or "R"
    view_pos = getattr(meta, "view_position", None)   # "CC" or "MLO"

    if laterality and view_pos:
        return f"{laterality}-{view_pos}"

    # Fall back to filename heuristics (use precise patterns, avoid
    # false positives like "L" matching inside "MLO").
    #
    # Accepted patterns:
    #   L_CC, L-CC, LCC, LEFT_CC, LEFT-CC, LEFTCC
    #   R_MLO, R-MLO, RMLO, RIGHT_MLO, RIGHT-MLO
    #   L_ML, R_ML (INbreast shorthand for MLO)
    filename_upper = filename.upper()
    for (lat, lat_aliases), (vp, vp_aliases) in [
        (("L", ("L", "LEFT")), ("CC", ("CC",))),
        (("L", ("L", "LEFT")), ("MLO", ("MLO", "ML"))),
        (("R", ("R", "RIGHT")), ("CC", ("CC",))),
        (("R", ("R", "RIGHT")), ("MLO", ("MLO", "ML"))),
    ]:
        for lat_alias in lat_aliases:
            for vp_alias in vp_aliases:
                if re.search(rf"{lat_alias}[_\-]?{vp_alias}", filename_upper):
                    return f"{lat}-{vp}"

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Cannot determine view for file {filename}",
    )


# ── endpoints ────────────────────────────────────────────────────────


@router.post("/upload", response_model=StudyUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_study(
    db: DBSession,
    files: List[UploadFile] = File(...),
    patient_code: str = Form(...),
    study_date: Optional[str] = Form(None),
) -> StudyUploadResponse:
    """Upload 1–4 DICOM (.dcm), JPEG (.jpg, .jpeg), or PNG (.png) files to create a new study.

    For each file the endpoint:

    1. Reads raw bytes and runs ``parse_dicom`` to extract metadata + preview.
    2. Determines the mammography view (*L-CC*, *R-CC*, *L-MLO*, *R-MLO*).
    3. Creates a ``Patient`` record (or reuses an existing one by ``patient_code``).
    4. Creates a ``Study`` record.
    5. Creates matching ``Image`` records.
    6. Uploads the raw file and PNG preview to MinIO.
    7. Returns presigned preview URLs.
    """
    # ── basic validation ─────────────────────────────────────────────
    if len(files) < 1 or len(files) > 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Must upload between 1 and 4 files",
        )

    supported_extensions = (".dcm", ".dicom", ".jpg", ".jpeg", ".png")
    for upload_file in files:
        filename = (upload_file.filename or "").lower()
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        if ext and ("." + ext) not in supported_extensions:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Unsupported file format for {upload_file.filename!r}. "
                    "Accepted formats: DICOM (.dcm), JPEG (.jpg, .jpeg), PNG (.png)."
                ),
            )

    patient_code = patient_code.strip()
    if not patient_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="patient_code is required",
        )

    parsed_study_date: Optional[date] = None
    if study_date:
        try:
            parsed_study_date = date.fromisoformat(study_date)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid study_date format: {study_date!r}. Expected YYYY-MM-DD.",
            )

    # ── parse every uploaded file ────────────────────────────────────
    files_data: List[Dict[str, Any]] = []

    for upload_file in files:
        raw_bytes = await upload_file.read()
        filename = upload_file.filename or "unknown"

        meta, preview_bytes = await parse_dicom(raw_bytes, filename)
        view = _view_from_metadata(meta, filename)

        # Use DICOM study_date as fallback when not supplied via form
        if parsed_study_date is None and meta.study_date is not None:
            parsed_study_date = meta.study_date

        files_data.append({
            "view": view,
            "raw_bytes": raw_bytes,
            "preview_bytes": preview_bytes,
            "original_filename": filename,
            "mime_type": upload_file.content_type or "application/dicom",
            "file_size_bytes": len(raw_bytes),
            "width": meta.columns,
            "height": meta.rows,
            "pixel_spacing_mm": meta.pixel_spacing[0] if meta.pixel_spacing else None,
            "bits_stored": meta.bits_stored or 12,
            "window_center": meta.window_center,
            "window_width": meta.window_width,
            "laterality": meta.laterality,
            "dicom_tags": {
                "study_instance_uid": meta.study_instance_uid,
                "series_instance_uid": meta.series_instance_uid,
                "sop_instance_uid": meta.sop_instance_uid,
                "modality": meta.modality,
                "patient_id": meta.patient_id,
                "study_description": meta.study_description,
                "series_description": meta.series_description,
                "transfer_syntax_uid": meta.transfer_syntax_uid,
            },
        })

    # ── upload DICOM + preview → get MinIO keys ──────────────────────
    # We need the study_id first, so we create the DB records now.
    study = await create_study(db, patient_code, parsed_study_date, files_data)

    image_responses: List[Dict[str, Any]] = []
    for fd in files_data:
        # Upload raw DICOM
        storage_path = await storage.upload_dicom(
            study_id=study.id,
            view=fd["view"],
            filename=fd["original_filename"],
            data=fd["raw_bytes"],
        )

        # Upload preview PNG if available
        preview_url: Optional[str] = None
        if fd.get("preview_bytes"):
            preview_key = await storage.upload_preview(
                study_id=study.id,
                view=fd["view"],
                preview_bytes=fd["preview_bytes"],
            )
            preview_url = await storage.get_presigned_url(preview_key)

        # Match the image record to its view
        matched = next(
            (img for img in study.images if img.view == fd["view"]),
            None,
        )

        image_responses.append({
            "id": matched.id if matched else None,
            "view": fd["view"],
            "preview_url": preview_url,
        })

        # Persist the actual MinIO storage_path on the image record
        if matched is not None and matched.storage_path != storage_path:
            matched.storage_path = storage_path
            db.add(matched)

    await db.flush()

    return StudyUploadResponse(
        study_id=study.id,
        patient_id=study.patient_id,
        images=image_responses,
    )


@router.get("", response_model=PaginatedResponse[StudyListItem])
async def list_studies(
    db: DBSession,
    patient_code: Optional[str] = Query(None, description="Filter by patient code"),
    status: Optional[str] = Query(None, description="Filter by study status"),
    date_from: Optional[date] = Query(None, description="Start date (inclusive, YYYY-MM-DD)"),
    date_to: Optional[date] = Query(None, description="End date (inclusive, YYYY-MM-DD)"),
    offset: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(20, ge=1, le=100, description="Max records to return"),
) -> PaginatedResponse[StudyListItem]:
    """List studies with optional filters.

    Results are ordered by ``study_date`` DESC, ``created_at`` DESC.
    """
    studies, total = await get_studies(
        db,
        patient_code=patient_code,
        status=status,
        date_from=date_from,
        date_to=date_to,
        offset=offset,
        limit=limit,
    )

    items = [
        StudyListItem(
            id=s.id,
            patient_code=s.patient.patient_code if s.patient else None,
            study_date=s.study_date,
            status=s.status,
            stage1_risk=s.stage1_risk,
            birads_overall=s.birads_overall,
            created_at=s.created_at,
        )
        for s in studies
    ]

    return PaginatedResponse(total=total, items=items)


@router.get("/{study_id}", response_model=StudyDetailResponse)
async def get_study(
    study_id: str,
    db: DBSession,
) -> StudyDetailResponse:
    """Get full details for a single study (includes images, diagnosis, annotations)."""
    study = await get_study_detail(db, study_id)
    if not study:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Study {study_id} not found",
        )

    # Build a plain dict from the ORM model so Pydantic's
    # ``from_attributes`` can validate it cleanly without tripping
    # over nested ORM objects typed as ``dict`` in the schema.
    data: Dict[str, Any] = {
        c.name: getattr(study, c.name)
        for c in study.__table__.columns
    }
    data["images"] = study.images                                    # → List[ImageResponse]

    # Transform diagnosis ORM → DiagnosisResponse-compatible dict
    if study.diagnosis:
        d = study.diagnosis
        stage1 = None
        if d.stage1_risk is not None:
            stage1 = {
                "risk": d.stage1_risk,
                "confidence": d.stage1_confidence or 0.0,
                "uncertainty": d.stage1_uncertainty or 0.0,
                "escalated": d.escalated or False,
                "latency_ms": d.stage1_latency_ms or 0,
            }
        stage2 = None
        if d.malignancy_score is not None:
            stage2 = {
                "malignancy_score": d.malignancy_score,
                "birads_overall": d.birads_overall or "",
                "fusion_prob": d.fusion_prob or 0.0,
                "global_prob": d.global_prob or 0.0,
                "local_prob": d.local_prob or 0.0,
                "cam_prob": d.cam_prob or 0.0,
                "latency_ms": d.stage2_latency_ms or 0,
            }
        lesions = []
        if d.lesions_json:
            for lesion in d.lesions_json:
                lesions.append({
                    "id": lesion.get("id", ""),
                    "view": lesion.get("view", ""),
                    "bbox": lesion.get("bbox", {}),
                    "type": lesion.get("type", "mass"),
                    "birads": lesion.get("birads", ""),
                    "suspicion": lesion.get("suspicion", "moderate"),
                    "confidence": lesion.get("confidence", 0.0),
                    "freq_anomaly_band": lesion.get("freq_anomaly_band"),
                    "description": lesion.get("description", ""),
                })
        contralateral = None
        if d.contralateral_comparison:
            contralateral = {
                "asymmetry_score": d.contralateral_comparison.get("asymmetry_score", 0.0),
                "findings": d.contralateral_comparison.get("findings", ""),
            }
        data["diagnosis"] = {
            "diagnosis_id": d.id,
            "study_id": d.study_id,
            "model_version": d.model_version,
            "status": d.status,
            "stage1": stage1,
            "stage2": stage2,
            "lesions": lesions,
            "contralateral_comparison": contralateral,
        }
    else:
        data["diagnosis"] = None

    data["annotations"] = [                                          # → List[Dict[str, Any]]
        orm_to_dict(a) for a in (study.annotations or [])
    ]

    return StudyDetailResponse.model_validate(data)
