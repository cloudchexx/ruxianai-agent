#!/usr/bin/env python3
"""Upload INbreast DICOM files to the MammoCoPilot API for testing.

Files follow pattern: {patient}_{hash}_MG_{L/R}_{CC/ML}_ANON.dcm
Patients with all 4 views (L-CC,R-CC,L-ML,R-ML) are grouped.
"""
import os, sys, glob, re, urllib.request, json, urllib.error
from pathlib import Path

BASE = "http://127.0.0.1:6006/api/v1"
DATA_DIR = "/root/autodl-tmp/work/test_data"

def group_by_patient(file_dir):
    """Group DICOM files by patient hash. Return only patients with >= 4 views."""
    files = glob.glob(os.path.join(file_dir, "*.dcm"))
    groups = {}
    for f in files:
        basename = os.path.basename(f)
        # Pattern: {patient_id}_{hash}_MG_{L/R}_{CC/ML}_ANON.dcm
        match = re.match(r'(\d+)_([a-f0-9]+)_MG_([LR])_(CC|ML)_ANON\.dcm', basename)
        if match:
            patient_hash = match.group(2)
            if patient_hash not in groups:
                groups[patient_hash] = []
            groups[patient_hash].append(f)
    
    # Return patients with exactly 4 views
    complete = {}
    for h, files in groups.items():
        if len(files) >= 4:
            complete[h] = files
    return complete

def upload_study(files, patient_code):
    """Upload DICOM files to the API."""
    import http.client
    import io
    
    boundary = '----MammoBoundary'
    
    # Build multipart body
    body = io.BytesIO()
    
    # patient_code field
    body.write(f'--{boundary}\r\n'.encode())
    body.write(b'Content-Disposition: form-data; name="patient_code"\r\n\r\n')
    body.write(f'{patient_code}\r\n'.encode())
    
    # files
    for f in files:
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
    
    req = urllib.request.Request(
        f"{BASE}/studies/upload",
        data=body_bytes,
        headers={
            'Content-Type': f'multipart/form-data; boundary={boundary}',
        },
        method='POST'
    )
    
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:500]
        return e.code, json.loads(body) if body else {"detail": str(e)}

if __name__ == '__main__':
    if not os.path.isdir(DATA_DIR):
        print(f"Data directory {DATA_DIR} not found. Skipping test.")
        sys.exit(0)
    
    groups = group_by_patient(DATA_DIR)
    print(f"Found {len(groups)} patients with 4+ views")
    
    # Test with first 3 patients
    tested = 0
    for patient_hash, files in sorted(groups.items())[:3]:
        patient_code = f"INB-{patient_hash[:8]}"
        print(f"\n=== Uploading {patient_code} ({len(files)} files) ===")
        for f in files[:4]:
            print(f"  {os.path.basename(f)}")
        
        code, result = upload_study(files[:4], patient_code)
        if code == 201:
            print(f"  SUCCESS: study_id={result.get('study_id','?')}")
            tested += 1
        else:
            print(f"  FAILED ({code}): {json.dumps(result, indent=2)[:300]}")
    
    print(f"\n=== {tested} patients uploaded ===")
