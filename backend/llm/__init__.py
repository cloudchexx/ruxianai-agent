from __future__ import annotations

from typing import Optional

from backend.llm.agent import MammoAgent

_agent: Optional[MammoAgent] = None


async def get_agent() -> MammoAgent:
    """Lazy-load singleton for MammoAgent (same pattern as CV models)."""
    global _agent
    if _agent is None:
        _agent = MammoAgent()
    return _agent


__all__ = [
    "MammoAgent",
    "get_agent",
]
