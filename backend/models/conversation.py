from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
    DateTime,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from backend.db.base import Base


class Conversation(Base):
    __tablename__ = "conversations"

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
    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), nullable=False
    )
    role: Mapped[str] = mapped_column(
        String(10),
        CheckConstraint("role IN ('user','assistant','system')"),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    intent_parsed: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    actions_taken: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    guardrail_hits: Mapped[List] = mapped_column(JSON, default=[])
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
