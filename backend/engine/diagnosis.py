from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple, cast

import torch
from PIL import Image

from backend.engine.birads import birads_classify
from backend.engine.cam_roi import ROIProcessor
from backend.engine.dffdg import DFFDGInference
from backend.engine.lasgam import LASGAMInference
from backend.utils.compat import run_in_thread

logger = logging.getLogger(__name__)

# ── Global model singletons (lazy-loaded, shared across requests) ──
_dffdg: Optional[DFFDGInference] = None
_lasgam: Optional[LASGAMInference] = None
_model_lock = asyncio.Lock()


async def _get_dffdg() -> DFFDGInference:
    """Lazy-load the DFFDG model singleton (thread-safe)."""
    global _dffdg
    if _dffdg is None:
        async with _model_lock:
            if _dffdg is None:  # double-checked locking
                loop = asyncio.get_running_loop()
                _dffdg = await loop.run_in_executor(None, DFFDGInference)
    return cast(DFFDGInference, _dffdg)


async def _get_lasgam() -> LASGAMInference:
    """Lazy-load the LAS-GAM model singleton (thread-safe)."""
    global _lasgam
    if _lasgam is None:
        async with _model_lock:
            if _lasgam is None:
                loop = asyncio.get_running_loop()
                _lasgam = await loop.run_in_executor(None, LASGAMInference)
    return cast(LASGAMInference, _lasgam)


class DiagnosisPipeline:
    """2-stage cascade diagnosis pipeline.

    Stage 1 — Screening (DFFDG):
        Runs per-view DFFDG on all 4 views. If all views score low
        (risk_level == "normal"), Stage 2 is skipped and the patient is
        classified as BI-RADS 1 (Negative).

    Stage 2 — Diagnosis (LAS-GAM):
        Runs 4-view LAS-GAM with CAM heatmaps, ROI extraction, SSIM
        asymmetry scoring. Produces a malignancy score, BI-RADS category,
        lesion annotations, and contralateral comparison.

    Models are lazy-loaded on first invocation and cached globally for
    the lifetime of the process. Heavy inference calls are offloaded to
    a thread pool via ``run_in_thread`` (uses ``loop.run_in_executor``
    for Python 3.8+).
    """

    async def run_stage1(self, images: Dict[str, Image.Image]) -> Dict[str, Any]:
        """Stage 1: DFFDG per-view screening.

        Args:
            images: {"L-CC": PIL, "L-MLO": PIL, "R-CC": PIL, "R-MLO": PIL}

        Returns dict with avg_score, max_score, per_view, risk_level.
        """
        dffdg = await _get_dffdg()
        result = await run_in_thread(dffdg.predict_views, images)
        return result

    async def run_stage2(self, images: Dict[str, Image.Image]) -> Dict[str, Any]:
        """Stage 2: LAS-GAM full 4-view diagnosis with CAM + ROI.

        Args:
            images: {"L-CC": PIL, "L-MLO": PIL, "R-CC": PIL, "R-MLO": PIL}

        Returns LASGAMInference.predict output plus ``roi_img_coords`` —
        feature-map ROI coordinates converted to image-pixel space.
        """
        lasgam = await _get_lasgam()
        result = await run_in_thread(lasgam.predict, images)

        # Convert feature-map coords to image-pixel coords
        roi_img_coords: Dict[str, Tuple[int, int]] = {}
        for side in ["L-MLO", "R-MLO"]:
            fm_coords = result["roi_coords"][side]
            img_coords = lasgam.feature_to_image_coords(fm_coords)
            roi_img_coords[side] = img_coords

        result["roi_img_coords"] = roi_img_coords
        return result

    async def run(
        self,
        images: Dict[str, Image.Image],
        patient_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run the full 2-stage cascade diagnosis pipeline.

        The returned dict matches the ``DiagnosisResponse`` schema fields
        used by the backend API.

        Args:
            images: {"L-CC": PIL, "L-MLO": PIL, "R-CC": PIL, "R-MLO": PIL}
            patient_id: Optional patient identifier (used to construct lesion IDs).

        Returns:
            dict with keys matching DiagnosisResponse:
                stage1: dict with risk, confidence, uncertainty, escalated, latency_ms
                stage2: dict or None (None if not escalated)
                lesions: list of lesion dicts
                contralateral_comparison: dict or None
                model_version: str
        """
        import time

        # ── Stage 1: Screening ──
        t1_start = time.perf_counter()
        stage1 = await self.run_stage1(images)
        stage1_latency = int((time.perf_counter() - t1_start) * 1000)

        escalated = stage1["risk_level"] != "normal"

        stage2_raw: Optional[Dict[str, Any]] = None
        stage2: Optional[Dict[str, Any]] = None
        lesions: List[Dict[str, Any]] = []
        contralateral: Optional[Dict[str, Any]] = None

        if escalated:
            # ── Stage 2: Full diagnosis ──
            t2_start = time.perf_counter()
            stage2_raw = await self.run_stage2(images)
            stage2_latency = int((time.perf_counter() - t2_start) * 1000)

            # BI-RADS classification
            birads, birads_desc = birads_classify(stage2_raw["fusion_score"])

            stage2 = {
                "malignancy_score": stage2_raw["fusion_score"],
                "birads_overall": birads,
                "fusion_prob": stage2_raw["fusion_score"],
                "global_prob": stage2_raw["global_score"],
                "local_prob": stage2_raw["local_score"],
                "cam_prob": stage2_raw["cam_score"],
                "latency_ms": stage2_latency,
            }

            # ── Process ROI → lesions ──
            roi_filtered = ROIProcessor.filter_rois(
                stage2_raw["roi_img_coords"], images,
            )

            pid_prefix = patient_id or "P"

            if roi_filtered["L-MLO"]:
                lesions.append({
                    "id": f"{pid_prefix}-L1",
                    "view": "L-MLO",
                    "bbox": roi_filtered["L-MLO"],
                    "type": "mass",
                    "birads": birads,
                    "suspicion": (
                        "high" if stage2_raw["fusion_score"] > 0.5 else "moderate"
                    ),
                    "confidence": stage2_raw["fusion_score"],
                    "asymmetry_score": stage2_raw.get("asymmetry_score", 0.0),
                    "description": f"AI-detected lesion (BI-RADS {birads})",
                })

            if roi_filtered["R-MLO"]:
                lesions.append({
                    "id": f"{pid_prefix}-R1",
                    "view": "R-MLO",
                    "bbox": roi_filtered["R-MLO"],
                    "type": "mass",
                    "birads": birads,
                    "suspicion": (
                        "high" if stage2_raw["fusion_score"] > 0.5 else "moderate"
                    ),
                    "confidence": stage2_raw["fusion_score"],
                    "asymmetry_score": stage2_raw.get("asymmetry_score", 0.0),
                    "description": f"AI-detected lesion (BI-RADS {birads})",
                })

            contralateral = {
                "asymmetry_score": stage2_raw.get("asymmetry_score", 0.0),
                "findings": (
                    f"Asymmetry score: {stage2_raw.get('asymmetry_score', 0.0):.3f}"
                ),
            }
        else:
            stage2_latency = 0
            birads = "1"

        # Per-view DFFDG scores from Stage 1
        per_view_scores: Dict[str, float] = {
            k: v["score"] for k, v in stage1.get("per_view", {}).items()
        }

        return {
            "stage1": {
                "risk": stage1["risk_level"],
                "confidence": stage1["max_score"],
                "uncertainty": 0.0,  # Phase 2: will add MC Dropout
                "escalated": escalated,
                "latency_ms": stage1_latency,
                "per_view_scores": per_view_scores,
            },
            "stage2": stage2,
            "lesions": lesions,
            "contralateral_comparison": contralateral,
            "model_version": "lasgam-v1.0",
            "stage2_raw": stage2_raw,
        }
