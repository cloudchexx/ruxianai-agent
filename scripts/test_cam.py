import urllib.request, json
STUDY = "a846a5bc-b69b-4693-9310-e1ffd3fb4cf2"
BASE = "http://127.0.0.1:6006/api/v1"

s = urllib.request.urlopen(f"{BASE}/studies/{STUDY}")
d = json.loads(s.read())
diag = d.get("diagnosis", {})
print(f"Status: {diag.get('status','?')}, lesions: {len(diag.get('lesions',[]))}")

for img in d["images"]:
    iid = img["id"]
    try:
        r = urllib.request.urlopen(f"{BASE}/images/{iid}/render?width=400")
        nsz = len(r.read())
    except Exception:
        nsz = -1
    try:
        r = urllib.request.urlopen(f"{BASE}/images/{iid}/render?overlays=heatmap&width=400")
        hsz = len(r.read())
    except Exception:
        hsz = -1
    tag = "CAM!" if nsz != hsz else "(same)"
    print(f"  {img['view']}: normal={nsz}B heatmap={hsz}B {tag}")
