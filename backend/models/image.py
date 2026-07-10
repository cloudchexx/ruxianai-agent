from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    JSON,
    DateTime,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from backend.db.base import Base


class Image(Base):
    __tablename__ = "images"

    __table_args__ = (
        UniqueConstraint("study_id", "view", name="uq_study_view"),
    )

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
    view: Mapped[str] = mapped_column(
        String(10),
        CheckConstraint("view IN ('L-CC','R-CC','L-MLO','R-MLO')"),
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    mime_type: Mapped[str] = mapped_column(
        String(50), default="application/dicom"
    )
    file_size_bytes: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True
    )
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pixel_spacing_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bits_stored: Mapped[int] = mapped_column(Integer, default=12)
    window_center: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    window_width: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    laterality: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True
    )
    dicom_tags: Mapped[Dict[str, Any]] = mapped_column(JSON, default={})
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # relationships
    study = relationship("Study", back_populates="images", lazy="selectin")
