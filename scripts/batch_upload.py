#!/usr/bin/env python3
"""Upload all INbreast patients with 4 complete views."""
import os, sys, glob, re, urllib.request, json, urllib.error
import io

BASE = "http://127.0.0.1:6006/api/v1"
DATA_DIR = "/root/autodl-tmp/work/test_data"

def group_by_patient(file_dir):
    files = glob.glob(os.path.join(file_dir, "*.dcm"))
    groups = {}
    for f in files:
        basename = os.path.basename(f)
        match = re.match(r'(\d+)_([a-f0-9]+)_MG_([LR])_(CC|ML|FB)_ANON\.dcm', basename)
        if match:
            patient_hash = match.group(2)
            if patient_hash not in groups:
                groups[patient_hash] = []
            groups[patient_hash].append(f)
    complete = {h: files for h, files in groups.items() if len(files) >= 4}
    return complete

def upload_study(files, patient_code):
    boundary = '----MammoBoundary'
    body = io.BytesIO()
    body.write(f'--{boundary}\r\n'.encode())
    body.write(b'Content-Disposition: form-data; name="patient_code"\r\n\r\n')
    body.write(f'{patient_code}\r\n'.encode())
    for f in files[:4]:
        filename = os.path.basename(f)
        with open(f, 'rb') as fh:
            content = fh.read()
        body.write(f'--{boundary}\r\n'.encode())
        body.write(f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'.encode())
        body.write(b'Content-Type: application/dicom\r\n\r\n')
        body.write(content)
        body.write(b'\r\n')
    body.write(f'--{boundary}--\r\n'.encode())
    body_bytes = body.getvalue()
    req = urllib.request.Request(f"{BASE}/studies/upload", data=body_bytes,
        headers={'Content-Type': f'multipart/form-data; boundary={boundary}'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:500]
        return e.code, json.loads(body) if body else {"detail": str(e)}

if __name__ == '__main__':
    if not os.path.isdir(DATA_DIR):
        print(f"{DATA_DIR} not found. Only previously uploaded files exist.")
        sys.exit(0)
    groups = group_by_patient(DATA_DIR)
    print(f"Found {len(groups)} patients with 4+ views")
    ok = 0
    for patient_hash, files in list(groups.items())[:5]:
        pc = f"INB-{patient_hash[:8]}"
        code, result = upload_study(files[:4], pc)
        if code == 201:
            print(f"  {pc}: OK (study={result.get('study_id','?')[:8]})")
            ok += 1
        else:
            detail = result.get('detail', str(result))[:100]
            print(f"  {pc}: FAIL ({code}) {detail}")
    print(f"\nDone: {ok} uploaded")
