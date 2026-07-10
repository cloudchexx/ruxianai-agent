"""Report generation, CRUD, and sign-off workflow endpoints.

Endpoints
---------
* POST   /studies/{study_id}/reports/generate  — generate a BI-RADS report from diagnosis
* GET    /studies/{study_id}/reports            — retrieve current report
* PUT    /studies/{study_id}/reports            — update report content
* PATCH  /studies/{study_id}/reports/status     — advance report status (draft→reviewed→signed)
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from backend.api.dependencies import DBSession
from backend.models.diagnosis import Diagnosis
from backend.models.patient import Patient
from backend.models.report import Report
from backend.models.study import Study
from backend.schemas.report import (
    ReportGenerateRequest,
    ReportResponse,
    ReportStatusUpdate,
    ReportUpdateRequest,
)

router = APIRouter()

# ── helpers ──────────────────────────────────────────────────────────


_VALID_TRANSITIONS: Dict[str, List[str]] = {
    "draft": ["reviewed"],
    "reviewed": ["draft", "signed"],
    "signed": [],
}


def _validate_status_transition(
    current: str, target: str, signed_by: Optional[str] = None,
) -> None:
    """Validate report status transition rules."""
    allowed = _VALID_TRANSITIONS.get(current, [])
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Cannot transition report status from '{current}' "
                f"to '{target}'. Allowed transitions: "
                f"{', '.join(allowed) if allowed else 'none (final state)'}."
            ),
        )
    if target == "signed" and not signed_by:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="signed_by is required when signing a report.",
        )


def _build_breast_density_label(density: Optional[str]) -> str:
    """Convert ACR breast density code to human-readable label."""
    labels = {
        "a": "a — 几乎全部为脂肪组织",
        "b": "b — 散在纤维腺体组织",
        "c": "c — 不均匀致密",
        "d": "d — 极度致密",
    }
    if density and density.lower() in labels:
        return labels[density.lower()]
    return density or "未评估"


def _get_birads_label(birads: Optional[str]) -> str:
    """Return a human-readable BI-RADS category label."""
    labels = {
        "0": "0 — 评估不完整",
        "1": "1 — 阴性",
        "2": "2 — 良性发现",
        "3": "3 — 可能良性",
        "4": "4 — 可疑恶性",
        "4A": "4A — 低度可疑",
        "4B": "4B — 中度可疑",
        "4C": "4C — 高度可疑",
        "5": "5 — 高度提示恶性",
        "6": "6 — 已活检证实恶性",
    }
    return labels.get(birads or "", birads or "未评估")


def _get_recommendation(birads: Optional[str]) -> str:
    """Return management recommendation based on BI-RADS category."""
    if not birads:
        return "请结合临床进一步评估。"

    mapping: Dict[str, str] = {
        "0": "需要 additional imaging 或既往检查对比。",
        "1": "常规筛查，建议按 age 组定期筛查。",
        "2": "常规筛查，建议按 age 组定期筛查。",
        "3": "建议短期随访（6个月），密切观察变化。",
        "4": "建议穿刺活检以明确病理诊断。",
        "4A": "建议穿刺活检（低度可疑）。",
        "4B": "建议穿刺活检（中度可疑）。",
        "4C": "建议穿刺活检（中度可疑，建议尽快安排）。",
        "5": "建议穿刺活检及手术评估。",
        "6": "已病理证实为恶性，请结合活检结果制定治疗方案。",
    }
    return mapping.get(birads, "请结合临床进一步评估。")


def _build_report_markdown(
    study: Study,
    diagnosis: Diagnosis,
    lesions: List[Dict[str, Any]],
    birads_label: str,
    malignancy_pct: float,
    breast_density: str,
) -> str:
    """Build a structured BI-RADS report in markdown format."""
    section_findings = "# 乳腺影像报告和数据系统 (BI-RADS) 报告\n\n"
    section_findings += "## 检查信息\n"
    section_findings += f"- 检查ID: {study.id}\n"
    section_findings += f"- 检查日期: {study.study_date}\n"
    section_findings += f"- 检查方式: {study.modality}\n"
    if study.description:
        section_findings += f"- 临床描述: {study.description}\n"
    section_findings += "\n"

    section_findings += "## 乳腺成分\n"
    section_findings += f"- 乳腺密度 (ACR): {breast_density}\n"
    section_findings += "\n"

    section_findings += "## 重要发现\n"
    if lesions:
        for i, lesion in enumerate(lesions, 1):
            lesion_type = lesion.get("type", "未分类")
            lesion_view = lesion.get("view", "")
            lesion_birads = lesion.get("birads", "")
            lesion_desc = lesion.get("description", "")
            lesion_conf = lesion.get("confidence", 0)

            section_findings += f"### 病灶 {i}\n"
            if lesion_view:
                section_findings += f"- 位置: {lesion_view}\n"
            section_findings += f"- 类型: {lesion_type}\n"
            if lesion_birads:
                section_findings += f"- 可疑度: {_get_birads_label(lesion_birads)}\n"
            if lesion_conf:
                section_findings += f"- AI 置信度: {lesion_conf:.2f}\n"
            if lesion_desc:
                section_findings += f"- 描述: {lesion_desc}\n"
            section_findings += "\n"
    else:
        section_findings += "未见明确可疑病灶。\n\n"

    section_findings += "## BI-RADS 评估\n"
    section_findings += f"- BI-RADS 分类: {birads_label}\n"
    section_findings += f"- 恶性概率: {malignancy_pct:.1f}%\n"
    section_findings += "\n"

    section_findings += "## 处理建议\n"
    section_findings += _get_recommendation(getattr(study, "birads_overall", None))
    section_findings += "\n"

    return section_findings


def _build_report_structured(
    study: Study,
    diagnosis: Diagnosis,
    lesions: List[Dict[str, Any]],
    birads: Optional[str],
    malignancy_score: Optional[float],
    breast_density: str,
) -> Dict[str, Any]:
    """Build structured JSON representation of the report sections."""
    return {
        "exam_info": {
            "study_id": study.id,
            "study_date": str(study.study_date) if study.study_date else None,
            "modality": study.modality,
            "description": study.description,
        },
        "breast_composition": {
            "density_acr": study.patient.breast_density if study.patient else None,
            "density_label": breast_density,
        },
        "key_findings": [
            {
                "index": i + 1,
                "view": lesion.get("view", ""),
                "type": lesion.get("type", ""),
                "birads": lesion.get("birads", ""),
                "description": lesion.get("description", ""),
                "confidence": lesion.get("confidence", 0),
            }
            for i, lesion in enumerate(lesions)
        ] if lesions else [],
        "birads_assessment": {
            "category": birads,
            "category_label": _get_birads_label(birads),
            "malignancy_score": malignancy_score,
            "malignancy_probability_pct": round(
                (malignancy_score or 0) * 100, 1
            ),
        },
        "recommendation": _get_recommendation(birads),
    }


# ── endpoints ────────────────────────────────────────────────────────


@router.post(
    "/{study_id}/reports/generate",
    response_model=ReportResponse,
)
async def generate_report(
    study_id: str,
    request: ReportGenerateRequest,
    db: DBSession,
) -> ReportResponse:
    """Generate a structured BI-RADS report from the completed diagnosis.

    The report is assembled from the study metadata, patient breast density,
    detected lesions, and BI-RADS assessment.  If a report already exists
    for this study, the version is incremented.

    Requires that the study exists **and** has a diagnosis with
    ``status == 'completed'``.
    """
    # ── verify study + diagnosis completeness ────────────────────────
    study_result = await db.execute(
        select(Study).where(Study.id == study_id)
    )
    study: Optional[Study] = study_result.scalar_one_or_none()
    if not study:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Study {study_id} not found.",
        )

    diag_result = await db.execute(
        select(Diagnosis).where(Diagnosis.study_id == study_id)
    )
    diagnosis: Optional[Diagnosis] = diag_result.scalar_one_or_none()
    if not diagnosis or diagnosis.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot generate report: study {study_id} has "
                f"{'no diagnosis' if not diagnosis else 'diagnosis status: ' + diagnosis.status}. "
                "A completed diagnosis is required."
            ),
        )

    # ── check for existing report ────────────────────────────────────
    existing_result = await db.execute(
        select(Report).where(Report.study_id == study_id)
    )
    existing_report: Optional[Report] = existing_result.scalar_one_or_none()
    version: int = (existing_report.version + 1) if existing_report else 1

    # ── gather data ──────────────────────────────────────────────────
    birads: Optional[str] = diagnosis.birads_overall or study.birads_overall
    malignancy_score: Optional[float] = (
        diagnosis.malignancy_score or study.malignancy_score
    )
    malignancy_pct: float = (malignancy_score or 0) * 100

    raw_lesions = diagnosis.lesions_json
    lesions: List[Dict[str, Any]] = (
        raw_lesions if isinstance(raw_lesions, list) else []
    )

    # Breast density from patient
    breast_density_code: Optional[str] = None
    if study.patient:
        breast_density_code = study.patient.breast_density
    breast_density_label: str = _build_breast_density_label(breast_density_code)

    birads_label: str = _get_birads_label(birads)

    # ── build report content ─────────────────────────────────────────
    content_md: str = _build_report_markdown(
        study, diagnosis, lesions, birads_label, malignancy_pct, breast_density_label,
    )
    content_structured: Dict[str, Any] = _build_report_structured(
        study, diagnosis, lesions, birads, malignancy_score, breast_density_label,
    )

    # ── create or update report ──────────────────────────────────────
    if existing_report:
        existing_report.version = version
        existing_report.content = content_md
        existing_report.content_structured = content_structured
        existing_report.status = "draft"
        existing_report.updated_at = datetime.utcnow()
        report = existing_report
    else:
        report = Report(
            id=str(uuid.uuid4()),
            study_id=study_id,
            diagnosis_id=diagnosis.id,
            version=version,
            content=content_md,
            content_structured=content_structured,
            status="draft",
        )
        db.add(report)

    # no explicit commit — DBSession dependency auto-commits

    # refresh to get server-defaults (created_at, updated_at)
    await db.flush()
    await db.refresh(report)

    return ReportResponse(
        id=report.id,
        study_id=report.study_id,
        diagnosis_id=report.diagnosis_id,
        version=report.version,
        status=report.status,
        content=report.content,
        content_structured=report.content_structured,
        reviewed_by=report.reviewed_by,
        signed_at=report.signed_at,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


@router.get(
    "/{study_id}/reports",
    response_model=ReportResponse,
)
async def get_reports(
    study_id: str,
    db: DBSession,
) -> ReportResponse:
    """Retrieve the current report for a study.

    Returns 404 if no report exists for the given study.
    """
    result = await db.execute(
        select(Report).where(Report.study_id == study_id)
    )
    report: Optional[Report] = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No report found for study {study_id}.",
        )

    return ReportResponse(
        id=report.id,
        study_id=report.study_id,
        diagnosis_id=report.diagnosis_id,
        version=report.version,
        status=report.status,
        content=report.content,
        content_structured=report.content_structured,
        reviewed_by=report.reviewed_by,
        signed_at=report.signed_at,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


@router.put(
    "/{study_id}/reports",
    response_model=ReportResponse,
)
async def update_report(
    study_id: str,
    request: ReportUpdateRequest,
    db: DBSession,
) -> ReportResponse:
    """Update the existing report's content and/or content_structured.

    Increments the version number on each update.
    """
    result = await db.execute(
        select(Report).where(Report.study_id == study_id)
    )
    report: Optional[Report] = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No report found for study {study_id}.",
        )

    if request.content is not None:
        report.content = request.content
    if request.content_structured is not None:
        report.content_structured = request.content_structured

    report.version += 1
    report.updated_at = datetime.utcnow()
    db.add(report)

    await db.flush()
    await db.refresh(report)

    return ReportResponse(
        id=report.id,
        study_id=report.study_id,
        diagnosis_id=report.diagnosis_id,
        version=report.version,
        status=report.status,
        content=report.content,
        content_structured=report.content_structured,
        reviewed_by=report.reviewed_by,
        signed_at=report.signed_at,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


@router.patch(
    "/{study_id}/reports/status",
    response_model=ReportResponse,
)
async def update_report_status(
    study_id: str,
    request: ReportStatusUpdate,
    db: DBSession,
) -> ReportResponse:
    """Advance the report status in the sign-off workflow.

    Allowed transitions
    -------------------
    * ``draft`` → ``reviewed``
    * ``reviewed`` → ``draft``
    * ``reviewed`` → ``signed``

    ``signed`` is a terminal state — once a report is signed it cannot
    be modified further.
    """
    result = await db.execute(
        select(Report).where(Report.study_id == study_id)
    )
    report: Optional[Report] = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No report found for study {study_id}.",
        )

    _validate_status_transition(
        report.status, request.status, request.signed_by,
    )

    report.status = request.status

    if request.status == "reviewed":
        report.reviewed_by = request.signed_by or report.reviewed_by
    elif request.status == "signed":
        report.signed_at = datetime.utcnow()
        report.reviewed_by = request.signed_by or report.reviewed_by

    report.updated_at = datetime.utcnow()
    db.add(report)

    await db.flush()
    await db.refresh(report)

    return ReportResponse(
        id=report.id,
        study_id=report.study_id,
        diagnosis_id=report.diagnosis_id,
        version=report.version,
        status=report.status,
        content=report.content,
        content_structured=report.content_structured,
        reviewed_by=report.reviewed_by,
        signed_at=report.signed_at,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )
