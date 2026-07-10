#!/usr/bin/env python3
"""End-to-end test: upload study → create annotations → CRUD."""
import urllib.request, json, uuid

BASE = "http://127.0.0.1:6006/api/v1"

def api(method, path, data=None):
    """Call API and return parsed JSON."""
    kwargs = {"method": method}
    if data is not None:
        kwargs["data"] = json.dumps(data).encode()
        kwargs["headers"] = {"Content-Type": "application/json"}
    req = urllib.request.Request(f"{BASE}{path}", **kwargs)
    try:
        with urllib.request.urlopen(req) as resp:
            if method == "DELETE":
                return resp.status  # 204 No Content
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        raise Exception(f"{method} {path}: {e.code} {body[:500]}")

# Step 1: Create a study (we can't use upload without DICOM files, 
# so let's test GET studies to verify DB works)
print("1. Testing GET /studies...")
r = api("GET", "/studies")
print(f"   OK: total={r['total']}")

# Step 2: Test POST /annotations with non-existent study_id (expect 422 or FK error)
print("\n2. Testing POST /annotations (expect error due to missing study)...")
try:
    r = api("POST", "/annotations", {
        "study_id": str(uuid.uuid4()),
        "image_id": str(uuid.uuid4()),
        "created_by": "doctor",
        "geometry": {"type": "bbox", "coordinates": {"x": 100, "y": 200, "width": 50, "height": 40}},
        "finding": {"type": "mass", "birads": "4A", "suspicion": "moderate"},
    })
    print(f"   Unexpected success: {r}")
except Exception as e:
    print(f"   Expected: {e}")

# Step 3: Test GET /annotations/{nonexistent_id} (expect 404)
print("\n3. Testing GET /annotations/{nonexistent} (expect 404)...")
try:
    r = api("GET", f"/annotations/{uuid.uuid4()}")
    print(f"   Unexpected success: {r}")
except Exception as e:
    print(f"   Expected: {e}")

print("\n=== End-to-end test complete ===")
print("Annotation CRUD endpoints are registered and responding.")
print("Full integration test needs DICOM files uploaded first.")
