"""Annotation CRUD endpoints — manage AI-proposed and doctor annotations.

State machine
-------------
* AI annotations: proposed → confirmed (doctor accepts) OR rejected (doctor dismisses)
* Doctor annotations: proposed → confirmed (auto-confirmed on create)
* When doctor MODIFIES an AI annotation:
    original → rejected, new record created with parent_id=original.id, status="modified"
* When doctor MODIFIES a doctor annotation: update in-place
* Delete: only doctor-created + status="proposed"
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from backend.api.dependencies import DBSession
from backend.api.ws_manager import ws_manager
from backend.models.annotation import Annotation
from backend.schemas.annotation import (
    AnnotationCreate,
    AnnotationResponse,
    AnnotationStatusUpdate,
    AnnotationUpdate,
)
from backend.services.study_service import orm_to_dict

logger = logging.getLogger(__name__)

router = APIRouter()


# ── helpers ──────────────────────────────────────────────────────────


def _parse_geometry(
    geometry: Dict[str, Any],
) -> tuple:
    """Extract ``geometry_type`` and ``coordinates`` from a geometry dict.

    Accepts both ``{"type": "bbox", "coordinates": {...}}`` and flat
    ``{"x": ..., "y": ..., "w": ..., "h": ...}`` forms.
    """
    geometry_type = geometry.get("type", "bbox")
    coordinates = geometry.get("coordinates", geometry)
    return geometry_type, coordinates


def _parse_finding(
    finding: Optional[Dict[str, Any]],
) -> tuple:
    """Extract ``finding_type``, ``birads``, ``suspicion_level`` from a finding dict."""
    if not finding:
        return None, None, None

    finding_type = finding.get("type")
    birads = finding.get("birads")
    suspicion_level = finding.get("suspicion") or finding.get("suspicion_level")
    return finding_type, birads, suspicion_level


def _apply_geometry_update(
    target: Annotation,
    geometry: Optional[Dict[str, Any]],
) -> None:
    """Apply geometry updates to an ORM annotation in-place."""
    if geometry is None:
        return
    target.geometry_type, target.coordinates = _parse_geometry(geometry)
    target.geometry_type = geometry.get("type", target.geometry_type)
    target.coordinates = geometry.get("coordinates", geometry)


def _apply_finding_update(
    target: Annotation,
    finding: Optional[Dict[str, Any]],
) -> None:
    """Apply finding updates to an ORM annotation in-place."""
    if finding is None:
        return
    if "type" in finding:
        target.finding_type = finding["type"]
    if "birads" in finding:
        target.birads = finding["birads"]
    new_suspicion = finding.get("suspicion") or finding.get("suspicion_level")
    if new_suspicion is not None:
        target.suspicion_level = new_suspicion


def _build_new_from_original(
    original: Annotation,
    body: AnnotationUpdate,
) -> Annotation:
    """Create a new Annotation record based on an original + update body.

    Used when a doctor modifies an AI-created annotation — the original is
    rejected and a new record with ``parent_id`` and ``version + 1`` is
    created.
    """
    # Resolve geometry
    new_geometry_type = original.geometry_type
    new_coordinates = original.coordinates
    if body.geometry is not None:
        new_geometry_type = body.geometry.get("type", original.geometry_type)
        new_coordinates = body.geometry.get("coordinates", body.geometry)

    # Resolve finding
    new_finding_type = original.finding_type
    new_birads = original.birads
    new_suspicion_level = original.suspicion_level
    if body.finding is not None:
        new_finding_type = body.finding.get("type", new_finding_type)
        new_birads = body.finding.get("birads", new_birads)
        new_suspicion_level = (
            body.finding.get("suspicion")
            or body.finding.get("suspicion_level")
            or new_suspicion_level
        )

    # Resolve description
    new_description = (
        body.description
        if body.description is not None
        else original.description
    )

    return Annotation(
        id=str(uuid.uuid4()),
        study_id=original.study_id,
        image_id=original.image_id,
        diagnosis_id=original.diagnosis_id,
        created_by="doctor",
        status="modified",
        parent_id=original.id,
        geometry_type=new_geometry_type,
        coordinates=new_coordinates,
        finding_type=new_finding_type,
        birads=new_birads,
        suspicion_level=new_suspicion_level,
        ai_confidence=original.ai_confidence,
        description=new_description,
        version=original.version + 1,
        modified_by="doctor",
    )


# ── endpoints ────────────────────────────────────────────────────────


@router.get(
    "/annotations/{annotation_id}",
    response_model=AnnotationResponse,
)
async def get_annotation(
    annotation_id: str,
    db: DBSession,
) -> AnnotationResponse:
    """Get a single annotation by ID.

    Returns 404 if the annotation does not exist.
    """
    result = await db.execute(
        select(Annotation).where(Annotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()
    if not annotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Annotation {annotation_id} not found",
        )

    return AnnotationResponse.model_validate(orm_to_dict(annotation))


@router.post(
    "/annotations",
    response_model=AnnotationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_annotation(
    body: AnnotationCreate,
    db: DBSession,
) -> AnnotationResponse:
    """Create a new annotation.

    * **Doctor-created** annotations (``created_by="doctor"``) get
      ``status="confirmed"`` automatically.
    * **AI-created** annotations (``created_by="AI"``) get
      ``status="proposed"``.
    """
    geometry_type, coordinates = _parse_geometry(body.geometry)
    finding_type, birads, suspicion_level = _parse_finding(body.finding)

    status_val = "confirmed" if body.created_by == "doctor" else "proposed"

    annotation = Annotation(
        id=str(uuid.uuid4()),
        study_id=body.study_id,
        image_id=body.image_id,
        diagnosis_id=body.diagnosis_id,
        created_by=body.created_by,
        status=status_val,
        geometry_type=geometry_type,
        coordinates=coordinates,
        finding_type=finding_type,
        birads=birads,
        suspicion_level=suspicion_level,
        description=body.description,
        version=1,
    )

    db.add(annotation)
    await db.commit()
    await db.refresh(annotation)

    logger.info(
        "Annotation %s created (created_by=%s, status=%s)",
        annotation.id,
        body.created_by,
        status_val,
    )

    annotation_data = orm_to_dict(annotation) or {}
    await ws_manager.broadcast_annotation_created(
        body.study_id, annotation.id, annotation_data,
    )

    return AnnotationResponse.model_validate(annotation_data)


@router.put(
    "/annotations/{annotation_id}",
    response_model=AnnotationResponse,
)
async def modify_annotation(
    annotation_id: str,
    body: AnnotationUpdate,
    db: DBSession,
) -> AnnotationResponse:
    """Modify an existing annotation.

    Behaviour depends on who created the original annotation and its
    current status:

    * **AI annotation** with status ``"proposed"`` or ``"confirmed"``:
      a *new* Annotation record is created (status ``"modified"``,
      ``parent_id`` pointing to the original).  The *original* is
      rejected (``status="rejected"``).

    * **Doctor annotation** (any status): the record is **updated
      in-place**.

    Returns the **active** annotation — either the newly created record
    or the updated original.
    """
    result = await db.execute(
        select(Annotation).where(Annotation.id == annotation_id)
    )
    original = result.scalar_one_or_none()
    if not original:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Annotation {annotation_id} not found",
        )

    # ── Doctor annotation → update in-place ──────────────────────────
    if original.created_by == "doctor":
        _apply_geometry_update(original, body.geometry)
        _apply_finding_update(original, body.finding)

        if body.description is not None:
            original.description = body.description

        if body.status is not None:
            original.status = body.status

        original.modified_by = "doctor"
        original.updated_at = datetime.utcnow()  # SQLite may not trigger onupdate

        db.add(original)
        await db.commit()
        await db.refresh(original)

        logger.info(
            "Annotation %s updated in-place by doctor",
            annotation_id,
        )

        annotation_data = orm_to_dict(original) or {}
        await ws_manager.broadcast_annotation_updated(
            original.study_id, original.id, annotation_data,
        )

        return AnnotationResponse.model_validate(annotation_data)

    # ── AI annotation with proposed/confirmed → create new + reject original ──
    if original.status not in ("proposed", "confirmed"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Cannot modify AI annotation with status "
                f"'{original.status}'; only 'proposed' or 'confirmed' "
                f"annotations can be modified"
            ),
        )

    new_annotation = _build_new_from_original(original, body)

    # Reject the original
    original.status = "rejected"
    original.updated_at = datetime.utcnow()
    db.add(original)

    db.add(new_annotation)

    await db.commit()
    await db.refresh(new_annotation)

    logger.info(
        "Annotation %s rejected; new annotation %s created (modified)",
        annotation_id,
        new_annotation.id,
    )

    new_data = orm_to_dict(new_annotation) or {}
    await ws_manager.broadcast_annotation_updated(
        original.study_id, original.id, {"replaced_by": new_annotation.id},
    )
    await ws_manager.broadcast_annotation_created(
        original.study_id, new_annotation.id, new_data,
    )

    return AnnotationResponse.model_validate(new_data)


@router.patch(
    "/annotations/{annotation_id}/status",
    response_model=AnnotationResponse,
)
async def update_annotation_status(
    annotation_id: str,
    body: AnnotationStatusUpdate,
    db: DBSession,
) -> AnnotationResponse:
    """Confirm or reject a **proposed** annotation.

    * ``confirmed`` — doctor accepts the AI proposal
    * ``rejected`` — doctor dismisses the AI proposal

    Only annotations with ``status="proposed"`` may be updated this way.
    """
    result = await db.execute(
        select(Annotation).where(Annotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()
    if not annotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Annotation {annotation_id} not found",
        )

    if annotation.status != "proposed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Cannot change status of '{annotation.status}' annotation; "
                f"only 'proposed' annotations can be confirmed or rejected"
            ),
        )

    annotation.status = body.status
    annotation.updated_at = datetime.utcnow()
    db.add(annotation)

    await db.commit()
    await db.refresh(annotation)

    logger.info(
        "Annotation %s status updated to '%s'",
        annotation_id,
        body.status,
    )

    annotation_data = orm_to_dict(annotation) or {}
    await ws_manager.broadcast_annotation_updated(
        annotation.study_id, annotation.id, annotation_data,
    )

    return AnnotationResponse.model_validate(annotation_data)


@router.delete(
    "/annotations/{annotation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_annotation(
    annotation_id: str,
    db: DBSession,
) -> None:
    """Delete a doctor-created **proposed** annotation.

    Rules
    -----
    * Only ``created_by="doctor"`` annotations may be deleted.
    * Only annotations with ``status="proposed"`` may be deleted.
    * AI annotations **cannot** be deleted — use PATCH status to
      ``"rejected"`` instead.
    * Confirmed annotations **cannot** be deleted — reject them first.
    """
    result = await db.execute(
        select(Annotation).where(Annotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()
    if not annotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Annotation {annotation_id} not found",
        )

    if annotation.created_by != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete AI annotations. Use PATCH /status with 'rejected' instead.",
        )

    if annotation.status != "proposed":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Cannot delete annotation with status '{annotation.status}'. "
                f"Only 'proposed' annotations may be deleted."
            ),
        )

    study_id = annotation.study_id
    annotation_id_for_log = annotation.id
    await db.delete(annotation)
    await db.commit()

    logger.info("Annotation %s deleted", annotation_id_for_log)

    await ws_manager.broadcast_annotation_deleted(study_id, annotation_id_for_log)
