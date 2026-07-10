#!/bin/bash
STUDY_ID="a5c8eded-6f5a-4aa1-8f4d-7e2ad0c6a0b9"

echo "=== Study $STUDY_ID ==="

# Get study detail and extract first image ID
RESP=$(curl -s http://127.0.0.1:6006/api/v1/studies/$STUDY_ID)
echo "$RESP" | /root/miniconda3/bin/python -c "
import sys, json
d = json.load(sys.stdin)
imgs = d.get('images', [])
for img in imgs[:6]:
    print(f'{img.get(\"id\")}  view={img.get(\"view\")}')
# Last line: FIRST_IMAGE_ID:xxx
if imgs:
    print(f'FIRST_IMAGE_ID:{imgs[0].get(\"id\")}')
" 2>&1 | tr -d '\r'

echo ""

# Extract the first image ID
IMG_ID=$(echo "$RESP" | /root/miniconda3/bin/python -c "
import sys, json
d = json.load(sys.stdin)
imgs = d.get('images', [])
if imgs:
    print(imgs[0].get('id', ''))
")

if [ -n "$IMG_ID" ]; then
    echo "=== CAM data for image: $IMG_ID ==="
    CAM_RESP=$(curl -s -w '\nHTTP:%{http_code}' http://127.0.0.1:6006/api/v1/images/$IMG_ID/cam-data)
    echo "$CAM_RESP" | tail -1
    echo "$CAM_RESP" | head -1 | /root/miniconda3/bin/python -c "
import sys, json
try:
    d = json.load(sys.stdin)
    cam = d.get('cam', {})
    print(f'cam views: {list(cam.keys()) if cam else \"no cam\"}')
    print(f'dffdg_scores: {d.get(\"dffdg_scores\", \"no\")}')
    print(f'asymmetry_score: {d.get(\"asymmetry_score\", \"no\")}')
    ssim = d.get('ssim_scores')
    if ssim:
        print(f'ssim: {len(ssim.get(\"scores\",[]))} patches')
    else:
        print('ssim: no data')
except Exception as e:
    d = json.loads(sys.stdin.read())
    print(f'Error response: {d}')
"
else
    echo "No images found"
fi
