from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
    DateTime,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from backend.db.base import Base


class Annotation(Base):
    __tablename__ = "annotations"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    study_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("studies.id", ondelete="CASCADE"),
        nullable=False,
    )
    diagnosis_id: Mapped[Optional[str]] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("diagnoses.id", ondelete="SET NULL"),
        nullable=True,
    )
    image_id: Mapped[Optional[str]] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("images.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by: Mapped[str] = mapped_column(
        String(20),
        CheckConstraint("created_by IN ('AI','doctor')"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(15),
        CheckConstraint("status IN ('proposed','confirmed','rejected','modified')"),
        default="proposed",
    )
    parent_id: Mapped[Optional[str]] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("annotations.id", ondelete="SET NULL"),
        nullable=True,
    )
    geometry_type: Mapped[str] = mapped_column(
        String(10),
        CheckConstraint("geometry_type IN ('bbox','polygon','point')"),
        nullable=False,
    )
    coordinates: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    finding_type: Mapped[Optional[str]] = mapped_column(
        String(30),
        CheckConstraint(
            "finding_type IN ('mass','calcification','asymmetry','architectural_distortion')"
        ),
        nullable=True,
    )
    birads: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    suspicion_level: Mapped[Optional[str]] = mapped_column(
        String(10),
        CheckConstraint("suspicion_level IN ('low','moderate','high')"),
        nullable=True,
    )
    ai_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    modified_by: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # relationships
    study = relationship("Study", back_populates="annotations", lazy="selectin")
    diagnosis = relationship("Diagnosis", back_populates="annotations", lazy="selectin")
