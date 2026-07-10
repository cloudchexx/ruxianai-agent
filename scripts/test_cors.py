"""Test CORS preflight from local machine."""
import urllib.request, ssl

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

URL = "https://u528859-78351e099688.westd.seetacloud.com:8443/api/v1/studies/upload"

headers = {
    "Origin": "http://localhost:5173",
    "Access-Control-Request-Method": "POST",
    "Access-Control-Request-Headers": "content-type",
}

req = urllib.request.Request(URL, method="OPTIONS", headers=headers)
try:
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        print(f"OPTIONS status: {resp.status}")
        for k, v in resp.headers.items():
            if 'access' in k.lower():
                print(f"  {k}: {v}")
except urllib.error.HTTPError as e:
    print(f"OPTIONS failed: {e.code}")
    for k, v in e.headers.items():
        if 'access' in k.lower():
            print(f"  {k}: {v}")
except Exception as e:
    print(f"Connection error: {e}")

# Also test actual POST with proper FormData-equivalent
print("\n--- Testing real POST with 4 minimal JPEGs ---")
import io, json
from PIL import Image
img = Image.new('L', (100, 100), 128)
buf = io.BytesIO()
img.save(buf, format='JPEG')
jpeg = buf.getvalue()

boundary = '----FrontendSim'
body = io.BytesIO()
body.write(f'--{boundary}\r\n'.encode())
body.write(b'Content-Disposition: form-data; name="patient_code"\r\n\r\n')
body.write(b'FRONTEND-TEST\r\n')
for fn in ['img_L_CC.jpg', 'img_R_CC.jpg', 'img_L_MLO.jpg', 'img_R_MLO.jpg']:
    body.write(f'--{boundary}\r\n'.encode())
    body.write(f'Content-Disposition: form-data; name="files"; filename="{fn}"\r\n'.encode())
    body.write(b'Content-Type: image/jpeg\r\n\r\n')
    body.write(jpeg)
    body.write(b'\r\n')
body.write(f'--{boundary}--\r\n'.encode())

req2 = urllib.request.Request(URL, data=body.getvalue(),
    headers={'Content-Type': f'multipart/form-data; boundary={boundary}'},
    method='POST')
try:
    with urllib.request.urlopen(req2, timeout=30, context=ctx) as resp:
        r = json.loads(resp.read())
        print(f"POST status: {resp.status}")
        print(f"  study_id: {r['study_id']}")
        print(f"  images: {[i['view'] for i in r['images']]}")
except urllib.error.HTTPError as e:
    body = e.read().decode()
    print(f"POST failed {e.code}: {body[:500]}")
except Exception as e:
    print(f"POST error: {e}")
