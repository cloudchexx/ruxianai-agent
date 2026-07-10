"""Test LEFT_CC, RIGHT_MLO filename patterns."""
import urllib.request, json, io, ssl
from PIL import Image

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

URL = "https://u528859-78351e099688.westd.seetacloud.com:8443/api/v1/studies/upload"
img = Image.new('L', (100, 100), 128)
buf = io.BytesIO(); img.save(buf, format='JPEG'); jpeg = buf.getvalue()

# Test filenames the user might use
test_names = ['C_0232_1.LEFT_CC.jpg', 'C_0232_1.RIGHT_CC.jpg',
              'C_0232_1.LEFT_MLO.jpg', 'C_0232_1.RIGHT_MLO.jpg']
boundary = '----TestFN'
body = io.BytesIO()
body.write(f'--{boundary}\r\n'.encode())
body.write(b'Content-Disposition: form-data; name="patient_code"\r\n\r\n')
body.write(b'LEFT-RIGHT-TEST\r\n')
for fn in test_names:
    body.write(f'--{boundary}\r\n'.encode())
    body.write(f'Content-Disposition: form-data; name="files"; filename="{fn}"\r\n'.encode())
    body.write(b'Content-Type: image/jpeg\r\n\r\n')
    body.write(jpeg)
    body.write(b'\r\n')
body.write(f'--{boundary}--\r\n'.encode())

req = urllib.request.Request(URL, data=body.getvalue(),
    headers={'Content-Type': f'multipart/form-data; boundary={boundary}'}, method='POST')
try:
    with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
        r = json.loads(resp.read())
        print(f"SUCCESS: {[i['view'] for i in r['images']]}")
except urllib.error.HTTPError as e:
    body_text = e.read().decode()
    print(f"FAILED ({e.code}): {body_text[:300]}")
except Exception as e:
    print(f"ERROR: {e}")
