#!/usr/bin/env python3
"""Test JPEG upload to find the "Field required" error."""
import urllib.request, json, io, os

BASE = "http://127.0.0.1:6006/api/v1"

# Create a minimal valid JPEG in memory (1x1 pixel red JPEG)
# Simple approach: use PIL if available, otherwise use a pre-made JPEG
try:
    from PIL import Image
    img = Image.new('L', (100, 100), color=128)
    buf = io.BytesIO()
    img.save(buf, format='JPEG')
    jpeg_data = buf.getvalue()
    print(f"Created test JPEG: {len(jpeg_data)} bytes")
except ImportError:
    print("PIL not available")
    exit(1)

# Test upload
boundary = '----TestBoundary'
body = io.BytesIO()
body.write(f'--{boundary}\r\n'.encode())
body.write(b'Content-Disposition: form-data; name="patient_code"\r\n\r\n')
body.write(b'JPEG-TEST\r\n')

# Test 1: upload with valid filename containing view info
filename = "patient1_L_CC.jpg"
body.write(f'--{boundary}\r\n'.encode())
body.write(f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'.encode())
body.write(b'Content-Type: image/jpeg\r\n\r\n')
body.write(jpeg_data)
body.write(b'\r\n')

body.write(f'--{boundary}--\r\n'.encode())

req = urllib.request.Request(
    f"{BASE}/studies/upload",
    data=body.getvalue(),
    headers={'Content-Type': f'multipart/form-data; boundary={boundary}'},
    method='POST'
)

try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(f"Status: {resp.status}")
        print(json.dumps(json.loads(resp.read()), indent=2)[:500])
except urllib.error.HTTPError as e:
    body_text = e.read().decode()
    print(f"FAILED {e.code}:")
    try:
        err = json.loads(body_text)
        print(json.dumps(err, indent=2)[:500])
    except:
        print(body_text[:500])
