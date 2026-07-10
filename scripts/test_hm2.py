import urllib.request, json
STUDY = "13e136ba-771a-4bd4-9cdc-05523207b4a1"
BASE = "http://127.0.0.1:6006/api/v1"

s = urllib.request.urlopen(f"{BASE}/studies/{STUDY}")
d = json.loads(s.read())
diag = d.get("diagnosis", {})
print(f"Diagnosis: {diag.get('status','none')}, lesions: {len(diag.get('lesions',[]))}")

for img in d["images"]:
    iid = img["id"]
    # Normal
    try:
        r = urllib.request.urlopen(f"{BASE}/images/{iid}/render?width=400")
        nsz = len(r.read())
    except Exception:
        nsz = -1
    # Heatmap
    try:
        r = urllib.request.urlopen(f"{BASE}/images/{iid}/render?overlays=heatmap&width=400")
        hsz = len(r.read())
    except Exception as e:
        hsz = -1
    print(f"  {img['view']}: normal={nsz}B heatmap={hsz}B", "DIFF!" if nsz != hsz else "(same)")
