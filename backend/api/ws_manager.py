"""WebSocket connection manager for real-time annotation & diagnosis events.

Shared between ``annotations.py`` (broadcast on CRUD) and ``ws.py``
(connection handling).  All methods are safe to call even when no
client is connected.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Track WebSocket connections grouped by study_id.

    A single flat singleton is used so that any module may import the
    manager and broadcast events without plumbing through DI.
    """

    def __init__(self) -> None:
        # study_id → [WebSocket, ...]
        self._connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, study_id: str, websocket: WebSocket) -> None:
        """Accept a WebSocket upgrade and register the connection."""
        await websocket.accept()

        if study_id not in self._connections:
            self._connections[study_id] = []
        self._connections[study_id].append(websocket)

        logger.info(
            "WebSocket connected for study %s (total %d)",
            study_id,
            len(self._connections[study_id]),
        )

    def disconnect(self, study_id: str, websocket: WebSocket) -> None:
        """Remove a disconnected client."""
        conns = self._connections.get(study_id, [])
        if websocket in conns:
            conns.remove(websocket)
            if not conns:
                del self._connections[study_id]

            logger.info(
                "WebSocket disconnected for study %s (remaining %d)",
                study_id,
                len(conns),
            )

    async def broadcast(self, study_id: str, event: str, data: Dict[str, Any]) -> None:
        """Send a JSON event to every client watching *study_id*."""
        conns = self._connections.get(study_id, [])
        if not conns:
            return

        payload = json.dumps({"event": event, "data": data}, default=str)

        # Broadcast to all connected clients; if any fail, remove them.
        dead: List[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
                logger.warning("WebSocket send failed, marking as dead")

        for ws in dead:
            self.disconnect(study_id, ws)

    async def broadcast_annotation_created(
        self, study_id: str, annotation_id: str, annotation_data: Dict[str, Any],
    ) -> None:
        await self.broadcast(
            study_id, "annotation.created",
            {"annotation_id": annotation_id, "annotation": annotation_data},
        )

    async def broadcast_annotation_updated(
        self, study_id: str, annotation_id: str, changes: Dict[str, Any],
    ) -> None:
        await self.broadcast(
            study_id, "annotation.updated",
            {"annotation_id": annotation_id, "changes": changes},
        )

    async def broadcast_annotation_deleted(
        self, study_id: str, annotation_id: str,
    ) -> None:
        await self.broadcast(
            study_id, "annotation.deleted",
            {"annotation_id": annotation_id},
        )

    async def broadcast_diagnosis_progress(
        self, study_id: str, stage: str, progress: float,
    ) -> None:
        await self.broadcast(
            study_id, "diagnosis.progress",
            {"stage": stage, "progress": progress},
        )

    async def broadcast_diagnosis_completed(
        self, study_id: str, diagnosis_id: str,
    ) -> None:
        await self.broadcast(
            study_id, "diagnosis.completed",
            {"diagnosis_id": diagnosis_id},
        )


# Singleton — shared across the process
ws_manager = ConnectionManager()
