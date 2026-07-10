"""Tests for the health-check endpoint."""

from __future__ import annotations


async def test_health_check(client):
    """GET /api/v1/health returns status ok and version."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["version"] == "0.1.0"
