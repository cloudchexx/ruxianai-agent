from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import (
    Date,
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


class Study(Base):
    __tablename__ = "studies"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    patient_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("patients.id", ondelete="CASCADE"),
        nullable=False,
    )
    study_date: Mapped[str] = mapped_column(Date, nullable=False)
    modality: Mapped[str] = mapped_column(String(10), default="MG")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="uploaded"
    )  # uploaded/screening/diagnosing/diagnosed/reported/signed
    clinical_info: Mapped[Dict[str, Any]] = mapped_column(JSON, default={})
    stage1_risk: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True
    )  # normal/suspicious/urgent
    birads_overall: Mapped[Optional[str]] = mapped_column(
        String(3), nullable=True
    )
    malignancy_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # relationships
    patient = relationship("Patient", back_populates="studies", lazy="selectin")
    images = relationship("Image", back_populates="study", lazy="selectin")
    diagnosis = relationship(
        "Diagnosis", back_populates="study", uselist=False, lazy="selectin"
    )
    annotations = relationship("Annotation", back_populates="study", lazy="selectin")
