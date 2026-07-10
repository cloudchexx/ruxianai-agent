"""WebSocket endpoint for real-time annotation & diagnosis sync.

Route: ``WS /ws/sessions/{study_id}``

Server → Client events
~~~~~~~~~~~~~~~~~~~~~~
- ``annotation.created``   — new annotation (AI or doctor)
- ``annotation.updated``   — annotation modified or status changed
- ``annotation.deleted``   — doctor-proposed annotation deleted
- ``diagnosis.progress``   — background diagnosis pipeline progress
- ``diagnosis.completed``  — diagnosis finished

Client → Server events
~~~~~~~~~~~~~~~~~~~~~~
- ``subscribe_view``       — client signals which view they're looking at
- ``viewport_change``      — sync viewport state (zoom/pan)
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.api.ws_manager import ws_manager

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/sessions/{study_id}")
async def study_websocket(
    websocket: WebSocket,
    study_id: str,
) -> None:
    """Real-time sync channel for a specific study.

    Clients connect to receive push events about annotations and
    diagnosis progress for the given *study_id*.  Clients may also
    send ``viewport_change`` events to synchronise viewport state
    across collaborators (future).
    """
    await ws_manager.connect(study_id, websocket)

    try:
        while True:
            raw = await websocket.receive_text()

            try:
                message: Dict[str, Any] = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "event": "error",
                    "data": {"message": "Invalid JSON"},
                })
                continue

            event = message.get("event")
            data = message.get("data", {})

            if event == "subscribe_view":
                # Client tells us which view they're on — could be used
                # to scope events in the future.
                logger.debug(
                    "Client subscribed to view %s for study %s",
                    data.get("view", "?"),
                    study_id,
                )

            elif event == "viewport_change":
                # Sync viewport (zoom/pan) to other clients watching the
                # same study.
                await ws_manager.broadcast(study_id, "viewport_changed", data)

            else:
                logger.debug(
                    "Unknown client event: %s for study %s", event, study_id,
                )

    except WebSocketDisconnect:
        ws_manager.disconnect(study_id, websocket)
    except Exception:
        ws_manager.disconnect(study_id, websocket)
        logger.exception("WebSocket error for study %s", study_id)
