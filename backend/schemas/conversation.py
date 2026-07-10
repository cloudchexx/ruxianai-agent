from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Agent chat request. study_id comes from URL path, session_id managed by client."""
    message: str
    session_id: Optional[str] = Field(default=None, description="Conversation session ID. Created automatically if not provided.")

    model_config = {"from_attributes": True}


class ChatResponse(BaseModel):
    """Agent chat response with guardrail and action transparency."""
    reply: str
    session_id: str
    actions: List[Dict[str, Any]] = Field(default_factory=list, description="Tools called and their results")
    guardrail_hit: bool = Field(default=False, description="Whether any safety guardrail was triggered")

    model_config = {"from_attributes": True}


class ConversationMessage(BaseModel):
    """Individual conversation message for history retrieval."""
    id: str
    role: str
    content: str
    actions_taken: Optional[List[Dict[str, Any]]] = Field(default=None)
    guardrail_hits: Optional[List[str]] = Field(default=None)
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ConversationSession(BaseModel):
    """Group of messages belonging to one conversation session."""
    session_id: str
    study_id: str
    messages: List[ConversationMessage] = Field(default_factory=list)
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
