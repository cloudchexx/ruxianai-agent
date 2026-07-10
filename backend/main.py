"""FastAPI application factory for MammoCoPilot."""
from __future__ import annotations

import eval_type_backport  # noqa: F401 — Python 3.8 backport for | union syntax
import os

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.core.config import settings
from backend.api.v1.router import api_router
from backend.db.base import Base
from backend.models import (  # noqa: F401 — ensure all models loaded for metadata
    Patient, Study, Image, Diagnosis, Annotation,
    Conversation, Report, ModelVersion, AuditLog,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup/shutdown hooks."""
    # ── Startup ──────────────────────────────────────────────────────────────
    from backend.db.session import engine, _is_sqlite

    async with engine.begin() as conn:
        if _is_sqlite:
            await conn.run_sync(Base.metadata.create_all)
    yield
    # ── Shutdown ─────────────────────────────────────────────────────────────
    await engine.dispose()


app = FastAPI(
    title="MammoCoPilot",
    description="AI-assisted mammography screening & diagnosis platform",
    version="0.1.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────────────────
app.include_router(api_router, prefix="/api/v1")
