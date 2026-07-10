"""Tests for the image endpoints (DICOM download and metadata)."""

from __future__ import annotations


async def test_get_image_dicom_not_found(client):
    """GET /images/{id}/dicom returns 404 for nonexistent image."""
    response = await client.get("/api/v1/images/nonexistent-id/dicom")
    assert response.status_code == 404
    detail = response.json().get("detail", "")
    assert "not found" in detail.lower()


async def test_get_image_info_not_found(client):
    """GET /images/{id}/info returns 404 for nonexistent image."""
    response = await client.get("/api/v1/images/nonexistent-id/info")
    assert response.status_code == 404
    detail = response.json().get("detail", "")
    assert "not found" in detail.lower()
