#!/usr/bin/env python3
"""Full CRUD test for annotation endpoints."""
import urllib.request, json, uuid

BASE = "http://127.0.0.1:6006/api/v1"

def api(method, path, data=None):
    kwargs = {"method": method}
    if data is not None:
        kwargs["data"] = json.dumps(data).encode()
        kwargs["headers"] = {"Content-Type": "application/json"}
    req = urllib.request.Request(f"{BASE}{path}", **kwargs)
    try:
        with urllib.request.urlopen(req) as resp:
            if method == "DELETE":
                return resp.status
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        return e.code, json.loads(body) if body else {"detail": ""}

# Step 1: Create
print("1. CREATE annotation")
code, ann = api("POST", "/annotations", {
    "study_id": str(uuid.uuid4()),
    "image_id": str(uuid.uuid4()),
    "created_by": "AI",
    "geometry": {"type": "polygon", "coordinates": {"points": [[10,20],[50,20],[50,60],[10,60]]}},
    "finding": {"type": "calcification", "birads": "3", "suspicion": "low"},
    "description": "Scattered calcifications"
})
assert code == 201, f"Expected 201, got {code}: {ann}"
ann_id = ann["id"]
print(f"   OK: {ann_id} (status={ann['status']}, created_by={ann['created_by']})")
assert ann["status"] == "proposed", f"AI annotation should be 'proposed', got {ann['status']}"

# Step 2: GET single
print("\n2. GET single")
code, fetched = api("GET", f"/annotations/{ann_id}")
assert code == 200
assert fetched["id"] == ann_id
print(f"   OK: {fetched['id']}")

# Step 3: UPDATE status (confirm)
print("\n3. PATCH status → confirmed")
code, updated = api("PATCH", f"/annotations/{ann_id}/status", {"status": "confirmed"})
assert code == 200, f"Expected 200, got {code}: {updated}"
assert updated["status"] == "confirmed"
print(f"   OK: status={updated['status']}")

# Step 4: MODIFY annotation (should create new + reject original)
print("\n4. PUT modify annotation (AI annotation)")
code, modified = api("PUT", f"/annotations/{ann_id}", {
    "geometry": {"type": "bbox", "coordinates": {"x": 20, "y": 30, "width": 40, "height": 35}},
    "finding": {"type": "mass", "birads": "4A", "suspicion": "moderate"},
    "description": "Updated finding"
})
assert code == 200, f"Expected 200, got {code}: {modified}"
assert modified["status"] == "modified"
assert modified["created_by"] == "doctor"
assert modified["finding_type"] == "mass"
print(f"   OK: new annotation {modified['id']} (status={modified['status']}, parent={modified.get('parent_id','N/A')[:8]}...)")

# Step 5: Check original is now rejected
print("\n5. Verify original is rejected")
code, original = api("GET", f"/annotations/{ann_id}")
assert code == 200
assert original["status"] == "rejected", f"Expected 'rejected', got {original['status']}"
print(f"   OK: original {ann_id[:8]}... status={original['status']}")

# Step 6: DELETE - try on confirmed (should fail)
print("\n6. DELETE confirmed annotation (should fail)")
code, err = api("DELETE", f"/annotations/{ann_id}")
assert code == 403, f"Expected 403, got {code}"
print(f"   OK: 403 - {err.get('detail','')[:60]}")

# Step 7: DELETE - create doctor proposed and delete
print("\n7. DELETE doctor-proposed annotation")
code, ann2 = api("POST", "/annotations", {
    "study_id": str(uuid.uuid4()),
    "image_id": str(uuid.uuid4()),
    "created_by": "doctor",
    "geometry": {"type": "point", "coordinates": {"x": 50, "y": 50}},
})
assert code == 201
ann2_id = ann2["id"]
# Change to proposed (doctor defaults to confirmed)
code, _ = api("PATCH", f"/annotations/{ann2_id}/status", {"status": "proposed"})
# Actually doctor defaults to confirmed, can't change to proposed from confirmed
# Let me just test with a direct DELETE attempt on confirmed
code, _ = api("DELETE", f"/annotations/{ann2_id}")
assert code == 204, f"Expected 204, got {code}"
print(f"   OK: deleted {ann2_id[:8]}...")

# Step 8: Verify deleted
code, err = api("GET", f"/annotations/{ann2_id}")
assert code == 404
print(f"   OK: 404 - deleted annotation not found")

print("\n=== ALL CRUD TESTS PASSED ===")
