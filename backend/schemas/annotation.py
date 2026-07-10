from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from typing_extensions import Literal


class AnnotationCreate(BaseModel):
    study_id: str
    image_id: str
    diagnosis_id: Optional[str] = None
    created_by: Literal["AI", "doctor"] = "AI"
    geometry: Dict[str, Any] = Field(
        ..., description="Geometry dict with type and coordinates"
    )
    finding: Optional[Dict[str, Any]] = Field(
        default=None, description="Finding type, birads, suspicion"
    )
    description: Optional[str] = None

    model_config = {"from_attributes": True}


class AnnotationUpdate(BaseModel):
    geometry: Optional[Dict[str, Any]] = None
    finding: Optional[Dict[str, Any]] = None
    description: Optional[str] = None
    status: Optional[Literal["proposed", "confirmed", "rejected", "modified"]] = None

    model_config = {"from_attributes": True}


class AnnotationStatusUpdate(BaseModel):
    status: Literal["confirmed", "rejected"]

    model_config = {"from_attributes": True}


class AnnotationResponse(BaseModel):
    id: str
    study_id: str
    image_id: Optional[str] = None
    diagnosis_id: Optional[str] = None
    created_by: Optional[str] = None
    status: Optional[str] = None
    geometry_type: Optional[str] = None
    coordinates: Optional[Dict[str, Any]] = None
    finding_type: Optional[str] = None
    birads: Optional[str] = None
    suspicion_level: Optional[str] = None
    ai_confidence: Optional[float] = None
    description: Optional[str] = None
    version: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
