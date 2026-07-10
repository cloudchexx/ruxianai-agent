from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Stage1Result(BaseModel):
    risk: str
    confidence: float
    uncertainty: float
    escalated: bool
    latency_ms: int

    model_config = {"from_attributes": True}


class Stage2Result(BaseModel):
    malignancy_score: float
    birads_overall: str
    fusion_prob: float
    global_prob: float
    local_prob: float
    cam_prob: float
    latency_ms: int

    model_config = {"from_attributes": True}


class LesionItem(BaseModel):
    id: str
    view: str
    bbox: Dict[str, Any]
    type_: str = Field(..., alias="type")
    birads: str
    suspicion: str
    confidence: float
    freq_anomaly_band: Optional[str] = None
    description: str = ""

    model_config = {"from_attributes": True, "populate_by_name": True}


class ContralateralComparison(BaseModel):
    asymmetry_score: float
    findings: str

    model_config = {"from_attributes": True}


class DiagnosisTriggerResponse(BaseModel):
    diagnosis_id: str
    status: str = "pending"
    stage1_result: Optional[str] = None

    model_config = {"from_attributes": True}


class DiagnosisResponse(BaseModel):
    diagnosis_id: str = Field(..., alias="id")
    study_id: str
    model_version: str
    status: str
    stage1: Optional[Stage1Result] = None
    stage2: Optional[Stage2Result] = None
    lesions: List[LesionItem] = []
    contralateral_comparison: Optional[ContralateralComparison] = None
    per_view_dffdg_scores: Optional[Dict[str, float]] = Field(
        None,
        description="Per-view DFFDG malignant probability scores, e.g. {\"L-CC\": 0.01, \"R-MLO\": 0.03}",
    )
    ssim_patch_scores: Optional[List[float]] = Field(
        None,
        description="Full SSIM per-patch distribution from LAS-GAM asymmetry analysis",
    )
    cam_heatmap_url: Optional[str] = Field(
        None,
        description="URL to the CAM data endpoint for client-side heatmap rendering",
    )

    model_config = {"from_attributes": True, "populate_by_name": True}
