from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch
from PIL import Image
from torchvision import transforms

# ── Import DFFDG from original file ──
# The original file is at engine/dffdg/dffdg.py — add engine/ to sys.path
# so we can do "from dffdg import DFFDG" like the existing joint_inference.py
_ENGINE_DIR = Path(__file__).resolve().parent.parent.parent / "engine"

if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

from dffdg import DFFDG


class DFFDGInference:
    """DFFDG per-view mammogram screening inference wrapper.

    Lazy-loads the model checkpoint on first use. Uses ImageNet normalisation
    (mean=[0.485,0.456,0.406], std=[0.229,0.224,0.225]) because the ResNet-50
    backbone is pretrained on ImageNet.
    """

    def __init__(
        self,
        checkpoint_path: Optional[str] = None,
        device: Optional[str] = None,
    ):
        from backend.core.config import settings

        self.checkpoint_path = checkpoint_path or settings.DFFDG_CHECKPOINT
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225],
            ),
        ])
        self._model: Optional[DFFDG] = None

    # ── Internals ──

    @property
    def model(self) -> DFFDG:
        if self._model is None:
            self._model = self._load_model()
        return self._model

    def _load_model(self) -> DFFDG:
        model = DFFDG(pretrained=True, num_classes=2)
        state = torch.load(self.checkpoint_path, map_location="cpu")
        if isinstance(state, dict) and "model_state_dict" in state:
            state = state["model_state_dict"]
        model.load_state_dict(state, strict=False)
        model.to(self.device)
        model.eval()
        return model

    # ── Single-view inference ──

    @torch.no_grad()
    def predict_single(self, image: Image.Image) -> dict:
        """Run DFFDG on a single mammogram view.

        Args:
            image: PIL.Image in any mode (will be converted to RGB).

        Returns:
            score:      float — malignant probability
            pred:       int   — 0=benign, 1=malignant
            confidence: float — probability of the predicted class
        """
        img_t = self.transform(image.convert("RGB")).unsqueeze(0).to(self.device)
        out = self.model(img_t)
        logits = out["logits"]
        probs = torch.softmax(logits, dim=1)

        score = float(probs[0, 1].item())
        pred = int(torch.argmax(logits, dim=1).item())
        confidence = float(probs[0, pred].item())

        return {"score": score, "pred": pred, "confidence": confidence}

    # ── 4-view inference ──

    @torch.no_grad()
    def predict_views(self, images: Dict[str, Image.Image]) -> Dict[str, Any]:
        """Screen all 4 views and return an aggregated result with risk level.

        Args:
            images: {"L-CC": PIL.Image, "L-MLO": PIL.Image,
                     "R-CC": PIL.Image, "R-MLO": PIL.Image}

        Returns:
            avg_score:  float — mean malignant probability across 4 views
            max_score:  float — max malignant probability across 4 views
            per_view:   dict  — per-view results keyed by view name
            risk_level: str   — "normal" | "suspicious" | "urgent"

        Risk classification thresholds:
            max_score < 0.05  → normal
            max_score >= 0.30 → urgent
            otherwise         → suspicious
        """
        view_order = ["L-CC", "L-MLO", "R-CC", "R-MLO"]
        per_view: Dict[str, Dict[str, Any]] = {}
        scores: List[float] = []

        for view_name in view_order:
            result = self.predict_single(images[view_name])
            per_view[view_name] = result
            scores.append(result["score"])

        avg_score = float(np.mean(scores))
        max_score = float(np.max(scores))

        # Risk classification
        if max_score < 0.05:
            risk_level = "normal"
        elif max_score >= 0.30:
            risk_level = "urgent"
        else:
            risk_level = "suspicious"

        return {
            "avg_score": avg_score,
            "max_score": max_score,
            "per_view": per_view,
            "risk_level": risk_level,
        }
