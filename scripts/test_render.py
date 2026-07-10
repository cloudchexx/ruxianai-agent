import urllib.request, json
s = urllib.request.urlopen("http://127.0.0.1:6006/api/v1/studies/03b00509-1296-4410-a7ee-19e52f1376cc")
d = json.loads(s.read())
for img in d["images"]:
    img_id = img["id"]
    try:
        r = urllib.request.urlopen(f"http://127.0.0.1:6006/api/v1/images/{img_id}/render")
        print(f"{img['view']}: {r.status} {len(r.read())} bytes OK")
    except urllib.error.HTTPError as e:
        print(f"{img['view']}: {e.code} {e.read().decode()[:100]}")
