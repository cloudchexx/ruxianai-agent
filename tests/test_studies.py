"""Tests for the studies CRUD endpoints.

All MinIO / S3 storage calls are mocked so tests can run without a real
object-storage server.
"""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

from PIL import Image


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _make_test_jpeg(size: tuple[int, int] = (100, 100)) -> bytes:
    """Build a minimal valid JPEG image in memory."""
    img = Image.new("RGB", size, color="gray")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# List / Detail
# ---------------------------------------------------------------------------
async def test_list_studies_empty(client):
    """GET /studies returns empty result when no studies exist."""
    response = await client.get("/api/v1/studies")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


async def test_get_study_not_found(client):
    """GET /studies/{id} returns 404 for nonexistent study."""
    response = await client.get("/api/v1/studies/nonexistent-id")
    assert response.status_code == 404
    detail = response.json().get("detail", "")
    assert "not found" in detail.lower()


# ---------------------------------------------------------------------------
# Upload — validation
# ---------------------------------------------------------------------------
async def test_upload_validation_no_data(client):
    """POST /studies/upload returns 422 when no form data is sent."""
    response = await client.post("/api/v1/studies/upload")
    assert response.status_code == 422


async def test_upload_validation_no_files(client):
    """POST /studies/upload returns 422 when patient_code is missing."""
    # Send only empty-body multipart (no files, no patient_code)
    response = await client.post("/api/v1/studies/upload", data={})
    assert response.status_code == 422


async def test_upload_validation_wrong_file_count(client):
    """POST /studies/upload returns 422 when too many files are sent."""
    test_jpeg = _make_test_jpeg()
    files = [
        ("files", (f"file_{i}.jpg", test_jpeg, "image/jpeg"))
        for i in range(5)  # endpoint allows max 4
    ]
    response = await client.post(
        "/api/v1/studies/upload",
        data={"patient_code": "TEST001"},
        files=files,
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Upload — success (mocked storage)
# ---------------------------------------------------------------------------
@patch("backend.api.v1.endpoints.studies.storage.get_presigned_url", new_callable=AsyncMock)
@patch("backend.api.v1.endpoints.studies.storage.upload_preview", new_callable=AsyncMock)
@patch("backend.api.v1.endpoints.studies.storage.upload_dicom", new_callable=AsyncMock)
async def test_upload_study_success(
    mock_upload_dicom,
    mock_upload_preview,
    mock_presigned,
    client,
):
    """POST /studies/upload creates a study with 4 views successfully."""
    # ── configure mocks ────────────────────────────────────────────
    mock_upload_dicom.return_value = "dicom/test-uuid/L-CC/test.dcm"
    mock_upload_preview.return_value = "previews/test-uuid/L-CC.png"
    mock_presigned.return_value = (
        "http://minio:9000/bucket/previews/test-uuid/L-CC.png?signature=..."
    )

    # ── build test data ────────────────────────────────────────────
    test_jpeg = _make_test_jpeg()

    files = [
        ("files", ("L_CC.jpg", test_jpeg, "image/jpeg")),
        ("files", ("R_CC.jpg", test_jpeg, "image/jpeg")),
        ("files", ("L_MLO.jpg", test_jpeg, "image/jpeg")),
        ("files", ("R_MLO.jpg", test_jpeg, "image/jpeg")),
    ]

    # ── execute ────────────────────────────────────────────────────
    response = await client.post(
        "/api/v1/studies/upload",
        data={"patient_code": "TEST001", "study_date": "2026-07-01"},
        files=files,
    )

    # ── assertions ─────────────────────────────────────────────────
    assert response.status_code == 201, response.text
    data = response.json()

    assert "study_id" in data, f"Missing study_id in {data}"
    assert "patient_id" in data, f"Missing patient_id in {data}"
    assert len(data["images"]) == 4, f"Expected 4 images, got {len(data['images'])}"

    views = {img["view"] for img in data["images"]}
    assert views == {"L-CC", "R-CC", "L-MLO", "R-MLO"}, f"Unexpected views: {views}"

    # Verify each image has an id and a preview_url
    for img in data["images"]:
        assert img["id"] is not None, f"Missing id for view {img['view']}"
        assert img["preview_url"] is not None, f"Missing preview_url for view {img['view']}"

    # Verify storage mocks were called
    assert mock_upload_dicom.call_count == 4
    assert mock_upload_preview.call_count == 4
    assert mock_presigned.call_count == 4

    # ── verify the study is now listable ───────────────────────────
    list_resp = await client.get("/api/v1/studies", params={"patient_code": "TEST001"})
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["total"] == 1

    # ── verify detail endpoint ─────────────────────────────────────
    detail_resp = await client.get(f"/api/v1/studies/{data['study_id']}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["id"] == data["study_id"]
    assert len(detail["images"]) == 4


@patch("backend.api.v1.endpoints.studies.storage.get_presigned_url", new_callable=AsyncMock)
@patch("backend.api.v1.endpoints.studies.storage.upload_preview", new_callable=AsyncMock)
@patch("backend.api.v1.endpoints.studies.storage.upload_dicom", new_callable=AsyncMock)
async def test_upload_study_single_file(
    mock_upload_dicom,
    mock_upload_preview,
    mock_presigned,
    client,
):
    """POST /studies/upload accepts a single JPEG file."""
    test_jpeg = _make_test_jpeg()
    mock_upload_dicom.return_value = "dicom/test-uuid/L-CC/single.dcm"
    mock_upload_preview.return_value = "previews/test-uuid/L-CC.png"
    mock_presigned.return_value = "http://minio:9000/bucket/previews/test-uuid/L-CC.png"

    response = await client.post(
        "/api/v1/studies/upload",
        data={"patient_code": "SINGLE"},
        files=[("files", ("L_CC.jpg", test_jpeg, "image/jpeg"))],
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert len(data["images"]) == 1
    assert data["images"][0]["view"] == "L-CC"
