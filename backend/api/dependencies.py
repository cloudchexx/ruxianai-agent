"""Shared FastAPI dependencies for the MammoCoPilot API."""
from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import get_db

__all__ = [
    "get_db",
    "DBSession",
]

if TYPE_CHECKING:
    from typing import Annotated
else:
    from typing_extensions import Annotated

# Re-export for convenience
DBSession = Annotated[AsyncSession, Depends(get_db)]
