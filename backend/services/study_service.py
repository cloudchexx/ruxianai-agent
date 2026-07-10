"""Business logic layer for study and image CRUD operations."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.models.image import Image
from backend.models.patient import Patient
from backend.models.study import Study


# ── helpers ──────────────────────────────────────────────────────────


def orm_to_dict(obj: Any) -> Optional[Dict[str, Any]]:
    """Convert a SQLAlchemy ORM instance to a plain ``dict``.

    Uses the mapped ``__table__.columns`` to produce a clean, flat
    dictionary suitable for Pydantic validation when the schema expects
    ``Dict[str, Any]`` rather than a nested ORM object.
    """
    if obj is None:
        return None
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


# ── study operations ─────────────────────────────────────────────────


async def create_study(
    db: AsyncSession,
    patient_code: str,
    study_date: Optional[date],
    files_data: List[Dict[str, Any]],
) -> Study:
    """Create (or reuse) a patient, create a study, and insert image records.

    All database operations happen within a single transaction owned by
    the caller (the ``get_db`` FastAPI dependency).  The caller is
    responsible for committing – this function only flushes so that
    generated UUIDs are available to subsequent MinIO uploads.

    Parameters
    ----------
    db : AsyncSession
        Active database session.
    patient_code : str
        Unique patient identifier.  If a ``Patient`` with this code
        already exists it is reused, otherwise a new one is created.
    study_date : date | None
        Date of the study.  Falls back to ``date.today()`` when ``None``.
    files_data : list[dict]
        One entry per uploaded file.  Each dict must contain at least:

        * ``view`` — standard mammography view (e.g. ``"L-CC"``)
        * ``storage_path`` — MinIO key returned by ``storage.upload_dicom``
        * ``original_filename`` — user-supplied filename
        * … plus optional ``width``, ``height``, ``pixel_spacing_mm``,
          ``bits_stored``, ``window_center``, ``window_width``,
          ``laterality``, ``dicom_tags``, ``file_size_bytes``, ``mime_type``

    Returns
    -------
    Study
        The newly created study, with ``.images`` and ``.patient``
        relationships populated.
    """
    # ── get-or-create patient ────────────────────────────────────────
    result = await db.execute(
        select(Patient).where(Patient.patient_code == patient_code)
    )
    patient = result.scalar_one_or_none()

    if patient is None:
        patient = Patient(
            id=str(uuid.uuid4()),
            patient_code=patient_code,
        )
        db.add(patient)
        await db.flush()

    # ── study_date fallback ──────────────────────────────────────────
    if study_date is None:
        study_date = date.today()

    # ── create study ─────────────────────────────────────────────────
    study_id = str(uuid.uuid4())
    study = Study(
        id=study_id,
        patient_id=patient.id,
        study_date=study_date,
    )
    db.add(study)
    await db.flush()

    # ── create images ────────────────────────────────────────────────
    for fd in files_data:
        image = Image(
            id=str(uuid.uuid4()),
            study_id=study_id,
            view=fd["view"],
            storage_path=fd.get("storage_path", "pending"),
            original_filename=fd.get("original_filename"),
            mime_type=fd.get("mime_type", "application/dicom"),
            file_size_bytes=fd.get("file_size_bytes"),
            width=fd.get("width"),
            height=fd.get("height"),
            pixel_spacing_mm=fd.get("pixel_spacing_mm"),
            bits_stored=fd.get("bits_stored", 12),
            window_center=fd.get("window_center"),
            window_width=fd.get("window_width"),
            laterality=fd.get("laterality"),
            dicom_tags=fd.get("dicom_tags", {}),
        )
        db.add(image)

    await db.flush()
    await db.refresh(study, attribute_names=["images", "patient"])

    return study


async def get_studies(
    db: AsyncSession,
    patient_code: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    offset: int = 0,
    limit: int = 20,
) -> Tuple[List[Study], int]:
    """List studies with optional filters and pagination.

    Returns
    -------
    (items, total)
        *items* – list of ``Study`` ORM objects (joined with ``Patient``)
        *total* – total number of matching records (ignores pagination)
    """
    base = select(Study).join(Patient, Study.patient_id == Patient.id)

    if patient_code:
        base = base.where(Patient.patient_code == patient_code)
    if status:
        base = base.where(Study.status == status)
    if date_from:
        base = base.where(Study.study_date >= date_from)
    if date_to:
        base = base.where(Study.study_date <= date_to)

    # total count
    count_q = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    # paginated fetch
    q = (
        base
        .order_by(Study.study_date.desc(), Study.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(q)).scalars().all()

    return list(rows), total


async def get_study_detail(db: AsyncSession, study_id: str) -> Optional[Study]:
    """Get a single study with all relationships eagerly loaded."""
    q = (
        select(Study)
        .where(Study.id == study_id)
        .options(
            selectinload(Study.patient),
            selectinload(Study.images),
            selectinload(Study.diagnosis),
            selectinload(Study.annotations),
        )
    )
    return (await db.execute(q)).scalar_one_or_none()


async def get_image(db: AsyncSession, image_id: str) -> Optional[Image]:
    """Get a single image by its primary key."""
    return (await db.execute(select(Image).where(Image.id == image_id))).scalar_one_or_none()
