from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import CheckConstraint, Integer, String, JSON, DateTime, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from backend.db.base import Base


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    patient_code: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )
    age: Mapped[Optional[int]] = mapped_column(
        Integer, CheckConstraint("age >= 0 AND age <= 120"), nullable=True
    )
    gender: Mapped[str] = mapped_column(String(10), default="female")
    breast_density: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True
    )  # ACR a/b/c/d
    medical_history: Mapped[Dict[str, Any]] = mapped_column(JSON, default={})
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # relationships
    studies = relationship("Study", back_populates="patient", lazy="selectin")
