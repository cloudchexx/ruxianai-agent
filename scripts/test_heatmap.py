import urllib.request, json
NEW_STUDY = "2e11ad55-9aea-4728-b595-1503909c5932"
BASE = "http://127.0.0.1:6006/api/v1"

# Get study
s = urllib.request.urlopen(f"{BASE}/studies/{NEW_STUDY}")
d = json.loads(s.read())
diag = d.get("diagnosis", {})
print(f"Status: {d['status']}, Diagnosis: {diag.get('status','none')}")
print(f"Lesions: {len(diag.get('lesions',[]))}")

# Test render without heatmap
for img in d["images"]:
    img_id = img["id"]
    # Normal render
    try:
        r = urllib.request.urlopen(f"{BASE}/images/{img_id}/render?width=400")
        print(f"  {img['view']}: {r.status} {len(r.read())}B (normal)")
    except Exception as e:
        print(f"  {img['view']}: ERROR {e}")

# Test render WITH heatmap
print("\n--- With heatmap overlay ---")
for img in d["images"]:
    img_id = img["id"]
    try:
        r = urllib.request.urlopen(f"{BASE}/images/{img_id}/render?overlays=heatmap&width=400")
        sz = len(r.read())
        print(f"  {img['view']}: {r.status} {sz}B (heatmap)")
    except urllib.error.HTTPError as e:
        print(f"  {img['view']}: {e.code} {e.read().decode()[:200]}")
    except Exception as e:
        print(f"  {img['view']}: ERROR {e}")
