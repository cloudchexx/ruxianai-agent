from __future__ import annotations

import uuid
from typing import Any, Dict, List

import numpy as np
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.annotation import Annotation
from backend.models.image import Image as ImageModel
from backend.engine.cam_roi import CAMExtractor


class AnnotationGenerator:
    """Generate annotation records from diagnosis pipeline output."""

    @staticmethod
    async def generate(
        db: AsyncSession,
        study_id: str,
        diagnosis_id: str,
        lesions: List[Dict[str, Any]],
        images: Dict[str, ImageModel],  # view → Image ORM record
    ) -> List[Annotation]:
        """
        Create Annotation records for each detected lesion.

        Args:
            db: async DB session
            study_id: parent study UUID
            diagnosis_id: parent diagnosis UUID
            lesions: list of lesion dicts from DiagnosisPipeline.run()
                     Each has: id, view, bbox {x,y,width,height}, type, birads,
                               suspicion, confidence, description
            images: view_name → Image ORM record (for image_id FK)

        Returns:
            list of created Annotation ORM records
        """
        annotations: List[Annotation] = []

        for lesion in lesions:
            view = lesion.get("view", "")
            image_record = images.get(view)
            if not image_record:
                continue

            bbox = lesion.get("bbox", {})
            annotation = Annotation(
                id=str(uuid.uuid4()),
                study_id=study_id,
                diagnosis_id=diagnosis_id,
                image_id=image_record.id,
                created_by="AI",
                status="proposed",
                geometry_type="bbox",
                coordinates=bbox,
                finding_type=lesion.get("type", "mass"),
                birads=lesion.get("birads"),
                suspicion_level=lesion.get("suspicion", "moderate"),
                ai_confidence=lesion.get("confidence", 0.0),
                description=lesion.get("description", ""),
                version=1,
            )
            db.add(annotation)
            annotations.append(annotation)

        await db.flush()
        return annotations
