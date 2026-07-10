from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class PatientCreate(BaseModel):
    patient_code: str = Field(..., max_length=50, description="Unique patient identifier")
    age: Optional[int] = Field(None, ge=0, le=120)
    gender: Optional[str] = Field(default="female")
    breast_density: Optional[str] = Field(None, pattern=r"^[abcd]$")
    medical_history: Optional[Dict[str, Any]] = Field(default={})

    model_config = {"from_attributes": True}


class PatientResponse(BaseModel):
    id: str
    patient_code: str
    age: Optional[int] = None
    gender: Optional[str] = None
    breast_density: Optional[str] = None
    medical_history: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PatientBrief(BaseModel):
    id: str
    patient_code: str

    model_config = {"from_attributes": True}
