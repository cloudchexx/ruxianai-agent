"""Aggregate all v1 endpoint routers into a single api_router."""
from __future__ import annotations

from fastapi import APIRouter

from backend.api.v1.endpoints import (
    annotations,
    chat,
    diagnosis,
    health,
    images,
    reports,
    studies,
    ws,
)

api_router = APIRouter()

api_router.include_router(health.router, tags=["health"])
api_router.include_router(studies.router, prefix="/studies", tags=["studies"])
api_router.include_router(diagnosis.router, tags=["diagnosis"])
api_router.include_router(images.router, prefix="/images", tags=["images"])
api_router.include_router(annotations.router, tags=["annotations"])
api_router.include_router(ws.router, tags=["websocket"])
api_router.include_router(chat.router, prefix="/studies", tags=["chat"])
api_router.include_router(reports.router, prefix="/studies", tags=["reports"])
