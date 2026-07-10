from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import (
    Boolean,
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


class Diagnosis(Base):
    __tablename__ = "diagnoses"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    study_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("studies.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="pending"
    )  # pending/running_stage1/running_stage2/completed/failed
    stage1_risk: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    stage1_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    stage1_uncertainty: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    stage1_latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    malignancy_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    birads_overall: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fusion_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    global_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    local_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cam_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    stage2_latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    lesions_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    contralateral_comparison: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    stage1_per_view: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    stage2_raw: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # relationships
    study = relationship("Study", back_populates="diagnosis", lazy="selectin")
    annotations = relationship("Annotation", back_populates="diagnosis", lazy="selectin")
