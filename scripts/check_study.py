import urllib.request, json
resp = urllib.request.urlopen("http://127.0.0.1:6006/api/v1/studies/efab113c-7222-4835-9732-15c4399aa82b")
d = json.loads(resp.read())
diag = d.get("diagnosis")
if diag:
    print("diagnosis keys:", list(diag.keys()))
    print("stage1:", diag.get("stage1"))
    print("lesions:", len(diag.get("lesions", [])))
    print("diagnosis_id:", diag.get("diagnosis_id"))
else:
    print("no diagnosis")
print("annotations:", len(d.get("annotations", [])))
print("images:", len(d.get("images", [])))
