#!/usr/bin/env python3
"""Test upload from LOCAL machine to remote AutoDL server (simulating frontend)."""
import urllib.request, json, io

REMOTE = "https://u528859-78351e099688.westd.seetacloud.com:8443/api/v1"
import ssl
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# Create a minimal JPEG
from PIL import Image
img = Image.new('L', (200, 200), color=128)
buf = io.BytesIO()
img.save(buf, format='JPEG')
jpeg_data = buf.getvalue()

# Upload 4 JPEGs with proper view filenames
boundary = '----LocalTest'
body = io.BytesIO()

# patient_code
body.write(f'--{boundary}\r\n'.encode())
body.write(b'Content-Disposition: form-data; name="patient_code"\r\n\r\n')
body.write(b'LOCAL-TEST-01\r\n')

# 4 images with view info in filename
for view_fn in ['TEST_L_CC.jpg', 'TEST_R_CC.jpg', 'TEST_L_MLO.jpg', 'TEST_R_MLO.jpg']:
    body.write(f'--{boundary}\r\n'.encode())
    body.write(f'Content-Disposition: form-data; name="files"; filename="{view_fn}"\r\n'.encode())
    body.write(b'Content-Type: image/jpeg\r\n\r\n')
    body.write(jpeg_data)
    body.write(b'\r\n')

body.write(f'--{boundary}--\r\n'.encode())

req = urllib.request.Request(
    f"{REMOTE}/studies/upload",
    data=body.getvalue(),
    headers={'Content-Type': f'multipart/form-data; boundary={boundary}'},
    method='POST'
)

print(f"Sending {len(body.getvalue())} bytes to {REMOTE}/studies/upload")
try:
    with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
        result = json.loads(resp.read())
        print(f"SUCCESS ({resp.status}):")
        print(f"  study_id: {result['study_id']}")
        print(f"  images: {len(result['images'])} views")
        for img in result['images']:
            print(f"    {img['view']}: {img['id'][:8]}...")
except urllib.error.HTTPError as e:
    body_text = e.read().decode()
    print(f"FAILED ({e.code}):")
    try:
        err = json.loads(body_text)
        print(json.dumps(err, indent=2)[:800])
    except:
        print(body_text[:500])
except Exception as e:
    print(f"CONNECTION ERROR: {e}")
