#!/usr/bin/env python3
"""Check existing studies and test annotation with a real study ID."""
import urllib.request, json

BASE = "http://127.0.0.1:6006/api/v1"

# List studies
resp = urllib.request.urlopen(f"{BASE}/studies?limit=1")
data = json.loads(resp.read())
print("Studies:", json.dumps(data, indent=2)[:500])

if data.get("items"):
    study_id = data["items"][0]["id"]
    # Get study detail to find image IDs
    resp = urllib.request.urlopen(f"{BASE}/studies/{study_id}")
    detail = json.loads(resp.read())
    images = detail.get("images", [])
    print(f"\nStudy {study_id} has {len(images)} images")
    
    if images:
        image_id = images[0]["id"]
        # Create annotation
        payload = json.dumps({
            "study_id": study_id,
            "image_id": image_id,
            "created_by": "doctor",
            "geometry": {"type": "bbox", "coordinates": {"x": 100, "y": 200, "width": 50, "height": 40}},
            "finding": {"type": "mass", "birads": "4A", "suspicion": "moderate"},
            "description": "Test annotation"
        }).encode()
        req = urllib.request.Request(f"{BASE}/annotations", data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            resp = urllib.request.urlopen(req)
            ann = json.loads(resp.read())
            print(f"\nCreated annotation: {ann['id']}")
            print(f"Status: {ann['status']}")
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            print(f"\nError {e.code}: {body[:300]}")
else:
    print("No studies in DB — upload one first")
