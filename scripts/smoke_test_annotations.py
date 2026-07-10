#!/usr/bin/env python3
"""Quick smoke test for annotation endpoints."""
import urllib.request
import json

BASE = "http://127.0.0.1:6006/api/v1"

# 1. POST /annotations — create a test annotation
data = json.dumps({
    "study_id": "00000000-0000-0000-0000-000000000001",
    "image_id": "00000000-0000-0000-0000-000000000001",
    "created_by": "doctor",
    "geometry": {"type": "bbox", "coordinates": {"x": 100, "y": 200, "width": 50, "height": 40}},
    "finding": {"type": "mass", "birads": "4A", "suspicion": "moderate"},
    "description": "Test annotation"
}).encode()

req = urllib.request.Request(
    f"{BASE}/annotations",
    data=data,
    headers={"Content-Type": "application/json"},
    method="POST"
)
try:
    resp = urllib.request.urlopen(req)
    ann = json.loads(resp.read())
    print("POST /annotations -> 201:", json.dumps(ann, indent=2)[:300])
    ann_id = ann["id"]
except urllib.error.HTTPError as e:
    print(f"POST failed: {e.code} {e.read().decode()}")
    ann_id = None

if ann_id:
    # 2. GET /annotations/{id}
    try:
        resp = urllib.request.urlopen(f"{BASE}/annotations/{ann_id}")
        print("\nGET /annotations/{id} -> 200 OK")
    except urllib.error.HTTPError as e:
        print(f"GET failed: {e.code} {e.read().decode()}")

    # 3. PATCH /annotations/{id}/status
    data = json.dumps({"status": "confirmed"}).encode()
    req = urllib.request.Request(
        f"{BASE}/annotations/{ann_id}/status",
        data=data,
        headers={"Content-Type": "application/json"},
        method="PATCH"
    )
    try:
        resp = urllib.request.urlopen(req)
        print("PATCH /annotations/{id}/status -> 200 OK")
    except urllib.error.HTTPError as e:
        print(f"PATCH failed: {e.code} {e.read().decode()}")

    # 4. DELETE /annotations/{id}
    # Note: can't delete confirmed, expect 403
    req = urllib.request.Request(
        f"{BASE}/annotations/{ann_id}",
        method="DELETE"
    )
    try:
        resp = urllib.request.urlopen(req)
        print("DELETE /annotations/{id} -> 204 NO CONTENT")
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"DELETE returned {e.code}: {body[:100]}")

print("\nSmoke test done.")
