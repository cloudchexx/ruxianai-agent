"""Diagnosis endpoints — trigger and retrieve 2-stage AI diagnosis."""
from __future__ import annotations

import asyncio
import io
import logging
import uuid
from typing import Any, Dict, List

import numpy as np

from fastapi import APIRouter, HTTPException, status
from PIL import Image as PILImage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.api.dependencies import DBSession, get_db
from backend.engine.diagnosis import DiagnosisPipeline
from backend.models.diagnosis import Diagnosis
from backend.models.study import Study
from backend.models.image import Image as ImageModel
from backend.annotation.generator import AnnotationGenerator
from backend.schemas.diagnosis import (
    DiagnosisTriggerResponse,
    DiagnosisResponse,
    Stage1Result,
    Stage2Result,
    LesionItem,
    ContralateralComparison,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# Track running diagnosis tasks: diagnosis_id → asyncio.Task
_running_tasks: Dict[str, asyncio.Task] = {}


async def _bytes_to_pil(data: bytes, filename: str, storage_key: str = "") -> PILImage.Image:
    """Convert raw file bytes to a PIL Image (DICOM or JPEG/PNG)."""
    from backend.utils.image_utils import bytes_to_pil as _sync

    try:
        return _sync(data, filename)
    except PILImage.UnidentifiedImageError:
        pass

    # Last resort: try the preview PNG
    if storage_key and "dicom/" in storage_key:
        from backend.services.storage import storage as _storage
        preview_key = storage_key.replace("dicom/", "previews/").rsplit("/", 1)[0] + ".png"
        try:
            preview_data = await _storage.download(preview_key)
            return PILImage.open(io.BytesIO(preview_data)).convert("L")
        except Exception:
            pass

    raise PILImage.UnidentifiedImageError(
        f"cannot identify image file for {filename}"
    )


async def _run_diagnosis(
    diagnosis_id: str,
    study_id: str,
    db_session_factory: Any = None,
) -> None:
    """Background task: run diagnosis pipeline, update DB."""
    from backend.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            # Fetch study with patient and images
            result = await db.execute(
                select(Study)
                .where(Study.id == study_id)
                .options(selectinload(Study.images), selectinload(Study.patient))
            )
            study = result.scalar_one_or_none()
            if not study:
                logger.error("Study %s not found for diagnosis %s", study_id, diagnosis_id)
                return

            # Load images from DB
            image_records = study.images
            images_by_view: Dict[str, ImageModel] = {
                img.view: img for img in image_records
            }

            # Download image data and convert to PIL (handles DICOM + JPEG)
            from backend.services.storage import storage

            pil_images: Dict[str, PILImage.Image] = {}
            for view, img_record in images_by_view.items():
                data = await storage.download(img_record.storage_path)
                pil_images[view] = await _bytes_to_pil(data, img_record.original_filename or "", img_record.storage_path or "")

            # Update diagnosis status
            diagnosis = await db.get(Diagnosis, diagnosis_id)
            if not diagnosis:
                logger.error("Diagnosis %s not found", diagnosis_id)
                return

            diagnosis.status = "running_stage1"
            await db.commit()

            # Run pipeline
            pipeline = DiagnosisPipeline()
            patient_code = study.patient.patient_code if study.patient else None
            result_data = await pipeline.run(pil_images, patient_id=patient_code)

            # ── Save CAM heatmaps and breast masks for MLO views ──
            stage2_raw = result_data.get("stage2_raw")
            if stage2_raw and stage2_raw.get("cam_heatmaps"):
                try:
                    from backend.engine.cam_roi import CAMExtractor as _CAMExtractor

                    cam_heatmaps = stage2_raw["cam_heatmaps"]
                    for view in ("L-MLO", "R-MLO"):
                        if view not in cam_heatmaps or view not in pil_images:
                            continue
                        cam_array = cam_heatmaps[view]
                        pil_img = pil_images[view]

                        # Render and save CAM heatmap overlay
                        heatmap_overlay = _CAMExtractor.render_heatmap(
                            pil_img, cam_array, alpha=0.6
                        )
                        heatmap_buf = io.BytesIO()
                        heatmap_overlay.save(heatmap_buf, format="PNG")
                        heatmap_buf.seek(0)

                        cam_key = f"heatmaps/{study_id}/{view}_cam.png"
                        await storage.upload_blob(cam_key, heatmap_buf.getvalue(), "image/png")

                        # Create and save breast mask
                        mask = _CAMExtractor.create_breast_mask(pil_img, threshold=15)
                        mask_buf = io.BytesIO()
                        PILImage.fromarray((mask.astype(np.uint8) * 255)).save(mask_buf, format="PNG")
                        mask_buf.seek(0)

                        mask_key = f"masks/{study_id}/{view}_mask.png"
                        await storage.upload_blob(mask_key, mask_buf.getvalue(), "image/png")

                        logger.debug("Saved CAM heatmap and mask for %s/%s", study_id, view)
                except Exception:
                    logger.warning("Failed to save CAM heatmaps/masks for study %s", study_id, exc_info=True)

            # Update diagnosis record
            diagnosis.status = "completed"
            diagnosis.model_version = result_data.get("model_version", diagnosis.model_version)

            s1 = result_data["stage1"]
            diagnosis.stage1_risk = s1["risk"]
            diagnosis.stage1_confidence = s1["confidence"]
            diagnosis.stage1_uncertainty = s1["uncertainty"]
            diagnosis.stage1_latency_ms = s1["latency_ms"]
            diagnosis.escalated = s1["escalated"]

            s2 = result_data.get("stage2")
            if s2:
                diagnosis.malignancy_score = s2["malignancy_score"]
                diagnosis.birads_overall = s2["birads_overall"]
                diagnosis.fusion_prob = s2["fusion_prob"]
                diagnosis.global_prob = s2["global_prob"]
                diagnosis.local_prob = s2["local_prob"]
                diagnosis.cam_prob = s2["cam_prob"]
                diagnosis.stage2_latency_ms = s2["latency_ms"]

            diagnosis.lesions_json = result_data.get("lesions", [])
            diagnosis.contralateral_comparison = result_data.get("contralateral_comparison")

            # Store per-view DFFDG scores from Stage 1
            s1_per_view = result_data.get("stage1", {}).get("per_view_scores")
            if s1_per_view:
                diagnosis.stage1_per_view = s1_per_view

            # Store raw Stage 2 data (CAM, SSIM, ROI, asymmetry)
            s2_raw = result_data.get("stage2_raw")
            if s2_raw:
                # Convert numpy arrays to lists for JSON serialization
                raw_for_db: Dict[str, Any] = {}
                raw_for_db["asymmetry_score"] = s2_raw.get("asymmetry_score")
                raw_for_db["ssim_scores"] = s2_raw.get("ssim_scores")

                # ROI coords in feature-map space
                raw_for_db["roi_coords"] = s2_raw.get("roi_coords")

                # CAM heatmaps: convert ndarray to list
                cam_heatmaps = s2_raw.get("cam_heatmaps", {})
                cam_serializable: Dict[str, List[List[float]]] = {}
                for v, arr in cam_heatmaps.items():
                    if hasattr(arr, "tolist"):
                        cam_serializable[v] = arr.tolist()
                    else:
                        cam_serializable[v] = arr
                raw_for_db["cam_heatmaps"] = cam_serializable

                diagnosis.stage2_raw = raw_for_db

            # Update study status
            study.status = "diagnosed"
            study.stage1_risk = s1["risk"]
            if s2:
                study.birads_overall = s2.get("birads_overall")
                study.malignancy_score = s2.get("malignancy_score")

            await db.commit()

            # Generate annotations from lesions
            lesions = result_data.get("lesions", [])
            if lesions:
                await AnnotationGenerator.generate(
                    db, study_id, diagnosis_id, lesions, images_by_view,
                )
                await db.commit()

            logger.info("Diagnosis %s completed for study %s", diagnosis_id, study_id)

        except Exception as e:
            logger.exception("Diagnosis %s failed: %s", diagnosis_id, e)
            try:
                async with AsyncSessionLocal() as db2:
                    diag = await db2.get(Diagnosis, diagnosis_id)
                    if diag:
                        diag.status = "failed"
                        diag.error_message = str(e)
                        await db2.commit()
            except Exception:
                pass
        finally:
            _running_tasks.pop(diagnosis_id, None)


@router.post(
    "/studies/{study_id}/diagnose",
    response_model=DiagnosisTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_diagnosis(
    study_id: str,
    db: DBSession,
) -> DiagnosisTriggerResponse:
    """Trigger the 2-stage diagnosis pipeline for a study (asynchronous).

    Returns immediately with a ``diagnosis_id``. Poll ``GET /diagnoses/{diagnosis_id}``
    to check status and retrieve results.
    """
    # Verify study exists
    result = await db.execute(select(Study).where(Study.id == study_id))
    study = result.scalar_one_or_none()
    if not study:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Study {study_id} not found",
        )

    # Check existing diagnosis
    result = await db.execute(
        select(Diagnosis).where(Diagnosis.study_id == study_id)
    )
    existing = result.scalar_one_or_none()

    if existing and existing.status not in ("failed",):
        # Return existing in-progress or completed diagnosis
        return DiagnosisTriggerResponse(
            diagnosis_id=existing.id,
            status=existing.status,
            stage1_result=existing.stage1_risk,
        )

    if existing and existing.status == "failed":
        # Reuse the failed record for a retry — reset status and re-launch
        diagnosis_id = existing.id
        existing.status = "pending"
        existing.error_message = None
        db.add(existing)
        diagnosis = existing
    else:
        # Create new diagnosis record
        diagnosis_id = str(uuid.uuid4())
        diagnosis = Diagnosis(
            id=diagnosis_id,
            study_id=study_id,
            model_version="lasgam-v1.0",
            status="pending",
        )
        db.add(diagnosis)

    # Update study status
    study.status = "screening"
    await db.commit()
    await db.refresh(diagnosis)

    # Launch background task
    task = asyncio.create_task(
        _run_diagnosis(diagnosis_id, study_id)
    )
    _running_tasks[diagnosis_id] = task

    return DiagnosisTriggerResponse(
        diagnosis_id=diagnosis_id,
        status="pending",
        stage1_result=None,
    )


async def _build_diagnosis_response(
    db: AsyncSession,
    diagnosis: Diagnosis,
) -> DiagnosisResponse:
    """Build a DiagnosisResponse from a Diagnosis ORM instance.

    Shared by both ``get_diagnosis`` and ``get_study_diagnosis``.
    """
    stage1 = None
    if diagnosis.stage1_risk is not None:
        stage1 = Stage1Result(
            risk=diagnosis.stage1_risk,
            confidence=diagnosis.stage1_confidence or 0.0,
            uncertainty=diagnosis.stage1_uncertainty or 0.0,
            escalated=diagnosis.escalated or False,
            latency_ms=diagnosis.stage1_latency_ms or 0,
        )

    stage2 = None
    if diagnosis.malignancy_score is not None:
        stage2 = Stage2Result(
            malignancy_score=diagnosis.malignancy_score,
            birads_overall=diagnosis.birads_overall or "",
            fusion_prob=diagnosis.fusion_prob or 0.0,
            global_prob=diagnosis.global_prob or 0.0,
            local_prob=diagnosis.local_prob or 0.0,
            cam_prob=diagnosis.cam_prob or 0.0,
            latency_ms=diagnosis.stage2_latency_ms or 0,
        )

    lesions = []
    if diagnosis.lesions_json:
        for lesion in diagnosis.lesions_json:
            lesions.append(LesionItem(
                id=lesion.get("id", ""),
                view=lesion.get("view", ""),
                bbox=lesion.get("bbox", {}),
                type_=lesion.get("type", "mass"),
                birads=lesion.get("birads", ""),
                suspicion=lesion.get("suspicion", "moderate"),
                confidence=lesion.get("confidence", 0.0),
                freq_anomaly_band=lesion.get("freq_anomaly_band"),
                description=lesion.get("description", ""),
            ))

    contralateral = None
    if diagnosis.contralateral_comparison:
        c = diagnosis.contralateral_comparison
        contralateral = ContralateralComparison(
            asymmetry_score=c.get("asymmetry_score", 0.0),
            findings=c.get("findings", ""),
        )

    # Per-view DFFDG scores from stage1_per_view
    per_view_dffdg = None
    if diagnosis.stage1_per_view:
        per_view_dffdg = {
            "L-CC": diagnosis.stage1_per_view.get("L-CC", 0.0),
            "L-MLO": diagnosis.stage1_per_view.get("L-MLO", 0.0),
            "R-CC": diagnosis.stage1_per_view.get("R-CC", 0.0),
            "R-MLO": diagnosis.stage1_per_view.get("R-MLO", 0.0),
        }

    # SSIM per-patch scores from stage2_raw
    ssim_patch_scores = None
    if diagnosis.stage2_raw:
        raw_ssim = diagnosis.stage2_raw.get("ssim_scores")
        if raw_ssim and isinstance(raw_ssim, list):
            ssim_patch_scores = raw_ssim

    # CAM data endpoint URL
    cam_heatmap_url = None
    if diagnosis.stage2_raw and diagnosis.stage2_raw.get("cam_heatmaps"):
        # Find the first MLO image for this study to construct the URL
        img_result = await db.execute(
            select(ImageModel).where(
                ImageModel.study_id == diagnosis.study_id,
                ImageModel.view.in_(["L-MLO", "R-MLO"]),
            ).limit(1)
        )
        mlo_image = img_result.scalar_one_or_none()
        if mlo_image:
            cam_heatmap_url = f"/api/v1/images/{mlo_image.id}/cam-data"

    return DiagnosisResponse(
        diagnosis_id=diagnosis.id,
        study_id=diagnosis.study_id,
        model_version=diagnosis.model_version,
        status=diagnosis.status,
        stage1=stage1,
        stage2=stage2,
        lesions=lesions,
        contralateral_comparison=contralateral,
        per_view_dffdg_scores=per_view_dffdg,
        ssim_patch_scores=ssim_patch_scores,
        cam_heatmap_url=cam_heatmap_url,
    )


@router.get("/diagnoses/{diagnosis_id}", response_model=DiagnosisResponse)
async def get_diagnosis(
    diagnosis_id: str,
    db: DBSession,
) -> DiagnosisResponse:
    """Get diagnosis result (poll until completed/failed).

    Returns the current state regardless of status — the caller should
    check ``status`` to distinguish *pending* / *running* / *completed* /
    *failed*.
    """
    result = await db.execute(
        select(Diagnosis).where(Diagnosis.id == diagnosis_id)
    )
    diagnosis = result.scalar_one_or_none()
    if not diagnosis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Diagnosis {diagnosis_id} not found",
        )

    return await _build_diagnosis_response(db, diagnosis)


@router.get(
    "/studies/{study_id}/diagnosis",
    response_model=DiagnosisResponse,
)
async def get_study_diagnosis(
    study_id: str,
    db: DBSession,
) -> DiagnosisResponse:
    """Get the latest diagnosis result for a study.

    This is the primary endpoint used by the frontend — it looks up
    diagnoses by *study_id* rather than *diagnosis_id*.
    """
    # First verify the study exists
    study_result = await db.execute(
        select(Study).where(Study.id == study_id)
    )
    study = study_result.scalar_one_or_none()
    if not study:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Study {study_id} not found",
        )

    # Find the most recent diagnosis for this study
    result = await db.execute(
        select(Diagnosis)
        .where(Diagnosis.study_id == study_id)
        .order_by(Diagnosis.created_at.desc())
        .limit(1)
    )
    diagnosis = result.scalar_one_or_none()
    if not diagnosis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No diagnosis found for study {study_id}",
        )

    return await _build_diagnosis_response(db, diagnosis)
