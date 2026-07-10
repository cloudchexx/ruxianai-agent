#!/bin/bash
echo "=== 检查列表 ==="
curl -s http://127.0.0.1:6006/api/v1/studies | python3 -c "
import sys, json
d = json.load(sys.stdin)
items = d.get('items', [d] if isinstance(d, dict) else [])
print(f'studies: {len(items)}')
for s in items[:5]:
    sid = str(s.get('id',''))[:8]
    print(f'  {sid}... status={s.get(\"status\")} birads={s.get(\"birads_overall\")}')
"

echo ""
echo "=== 取第一个 study 的详情 ==="
STUDY_ID=$(curl -s http://127.0.0.1:6006/api/v1/studies | python3 -c "
import sys, json
d = json.load(sys.stdin)
items = d.get('items', [])
if items:
    print(items[0].get('id',''))
" 2>&1)

if [ -n "$STUDY_ID" ]; then
    echo "Study ID: $STUDY_ID"
    
    echo "--- 诊断状态 ---"
    curl -s http://127.0.0.1:6006/api/v1/studies/$STUDY_ID/diagnosis | python3 -c "
import sys, json
d = json.load(sys.stdin)
print(f'status: {d.get(\"status\",\"N/A\")}')
s2 = d.get('stage2', {})
print(f'stage2 birads: {s2.get(\"birads_overall\",\"N/A\")}')
print(f'has stage2_raw: {d.get(\"cam_heatmap_url\") is not None}')
print(f'per_view_dffdg: {d.get(\"per_view_dffdg_scores\",\"N/A\")}')
print(f'ssim_patch_scores: {\"yes\" if d.get(\"ssim_patch_scores\") else \"no\"}')
print(f'cam_heatmap_url: {d.get(\"cam_heatmap_url\",\"N/A\")}')
" 2>&1

    echo "--- 图像列表 ---"
    curl -s http://127.0.0.1:6006/api/v1/studies/$STUDY_ID | python3 -c "
import sys, json
d = json.load(sys.stdin)
imgs = d.get('images', [])
print(f'images: {len(imgs)}')
for img in imgs[:4]:
    iid = str(img.get('id',''))[:8]
    print(f'  {iid}... view={img.get(\"view\")}')
# Get first image ID
if imgs:
    print('FIRST_IMAGE_ID:' + imgs[0].get('id',''))
" 2>&1 > /tmp/img_info.txt
    
    IMG_ID=$(grep 'FIRST_IMAGE_ID:' /tmp/img_info.txt | cut -d: -f2)
    cat /tmp/img_info.txt
    
    if [ -n "$IMG_ID" ]; then
        echo ""
        echo "=== 测试 CAM data 端点 ==="
        echo "Image: $IMG_ID"
        HTTP_CODE=$(curl -s -o /tmp/cam_resp.json -w '%{http_code}' http://127.0.0.1:6006/api/v1/images/$IMG_ID/cam-data)
        echo "HTTP: $HTTP_CODE"
        if [ "$HTTP_CODE" = "200" ]; then
            python3 -c "
import json
with open('/tmp/cam_resp.json') as f:
    d = json.load(f)
print(f'cam views: {list(d.get(\"cam\",{}).keys())}')
print(f'dffdg_scores: {d.get(\"dffdg_scores\")}')
print(f'asymmetry_score: {d.get(\"asymmetry_score\")}')
print(f'ssim_scores: {d.get(\"ssim_scores\")}')
" 2>&1
        else
            echo "Error response:"
            cat /tmp/cam_resp.json
        fi
    fi
else
    echo "No studies found."
fi
