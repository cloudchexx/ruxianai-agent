from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ImageResponse(BaseModel):
    id: str
    study_id: str
    view: str
    storage_path: str
    original_filename: Optional[str] = None
    mime_type: Optional[str] = None
    file_size_bytes: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    laterality: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ImageBrief(BaseModel):
    id: str
    view: str
    preview_url: Optional[str] = Field(default=None)

    model_config = {"from_attributes": True}
