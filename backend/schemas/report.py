from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field
from typing_extensions import Literal


class ReportGenerateRequest(BaseModel):
    """Request to generate a BI-RADS structured report."""
    audience: str = Field(
        default="radiologist",
        description="Target audience: radiologist, breast_surgeon, or patient"
    )

    model_config = {"from_attributes": True}


class ReportUpdateRequest(BaseModel):
    """Request to update report content."""
    content: Optional[str] = Field(default=None, description="Markdown content")
    content_structured: Optional[Dict[str, Any]] = Field(default=None, description="Structured JSON content")

    model_config = {"from_attributes": True}


class ReportResponse(BaseModel):
    """Report detail response."""
    id: str
    study_id: str
    diagnosis_id: Optional[str] = None
    version: int = 1
    status: str = "draft"
    content: Optional[str] = None
    content_structured: Optional[Dict[str, Any]] = None
    reviewed_by: Optional[str] = None
    signed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ReportStatusUpdate(BaseModel):
    """Update report status in the sign-off workflow."""
    status: Literal["draft", "reviewed", "signed"]
    signed_by: Optional[str] = Field(default=None, description="Signer name (required for 'signed' status)")

    model_config = {"from_attributes": True}


class ReportBrief(BaseModel):
    """Brief report info for list views."""
    id: str
    study_id: str
    status: str
    version: int
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
