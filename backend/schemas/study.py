from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from backend.schemas.image import ImageResponse


class StudyCreate(BaseModel):
    patient_code: str = Field(..., max_length=50)
    study_date: Optional[date] = Field(default=None)
    modality: Optional[str] = Field(default="MG")
    description: Optional[str] = None
    clinical_info: Optional[Dict[str, Any]] = Field(default={})

    model_config = {"from_attributes": True}


class StudyListItem(BaseModel):
    study_id: str = Field(..., alias="id")
    patient_code: Optional[str] = None
    study_date: Optional[date] = None
    status: Optional[str] = None
    stage1_risk: Optional[str] = None
    birads_overall: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True, "populate_by_name": True}


class StudyDetailResponse(BaseModel):
    id: str
    patient_id: str
    study_date: Optional[date] = None
    modality: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    clinical_info: Optional[Dict[str, Any]] = None
    stage1_risk: Optional[str] = None
    birads_overall: Optional[str] = None
    malignancy_score: Optional[float] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    images: List[ImageResponse] = Field(default_factory=list)
    diagnosis: Optional[Dict[str, Any]] = None
    annotations: List[Dict[str, Any]] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class StudyUploadResponse(BaseModel):
    study_id: str
    patient_id: str
    images: List[Dict[str, Any]] = Field(default_factory=list)  # id, view, preview_url

    model_config = {"from_attributes": True}
