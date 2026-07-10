#!/bin/bash
echo "=== 1. 最新 study ==="
STUDY=$(curl -s http://127.0.0.1:6006/api/v1/studies | /root/miniconda3/bin/python -c "import sys,json; d=json.load(sys.stdin); items=d.get('items',[]); print(items[0]['id'] if items else 'none')")
echo "study_id: $STUDY"

echo ""
echo "=== 2. 诊断 (新路由) ==="
DIAG=$(curl -s -w '\nHTTP:%{http_code}' http://127.0.0.1:6006/api/v1/studies/$STUDY/diagnosis 2>&1)
CODE=$(echo "$DIAG" | tail -1)
echo "HTTP: $CODE"
BODY=$(echo "$DIAG" | head -n -1)
echo "Response: ${BODY:0:300}"

echo ""
echo "=== 3. 第一个 image ==="
IMG=$(curl -s http://127.0.0.1:6006/api/v1/studies/$STUDY | /root/miniconda3/bin/python -c "import sys,json; d=json.load(sys.stdin); imgs=d.get('images',[]); print(imgs[0]['id'] if imgs else 'none')")
echo "image_id: $IMG"

echo ""
echo "=== 4. CAM data ==="
if [ "$IMG" != "none" ]; then
    CAM=$(curl -s -w '\nHTTP:%{http_code}' http://127.0.0.1:6006/api/v1/images/$IMG/cam-data 2>&1)
    CCODE=$(echo "$CAM" | tail -1)
    echo "HTTP: $CCODE"
    CBODY=$(echo "$CAM" | head -n -1)
    if [ "$CCODE" = "200" ]; then
        echo "Has cam data!"
        echo "$CBODY" | /root/miniconda3/bin/python -c "
import sys,json; d=json.load(sys.stdin)
cam=d.get('cam',{}); print(f'cam views: {list(cam.keys())}')
print(f'dffdg: {d.get(\"dffdg_scores\",{})}')
print(f'asymmetry: {d.get(\"asymmetry_score\")}')
" 2>&1
    else
        echo "NO cam data - stage2_raw is NULL"
        echo "Checking DB..."
        /root/miniconda3/bin/python -c "
import sqlite3
db=sqlite3.connect('/root/autodl-tmp/work/data/mammocopilot.db')
cur=db.cursor()
cur.execute('PRAGMA table_info(diagnoses)')
cols=[r[1] for r in cur.fetchall()]
print('diagnoses columns:', cols)
has_raw = 'stage2_raw' in cols
print('stage2_raw column exists:', has_raw)
cur.execute('SELECT id, stage2_raw IS NOT NULL as has_raw, stage1_per_view IS NOT NULL as has_pv FROM diagnoses ORDER BY id DESC LIMIT 3')
rows=cur.fetchall()
for r in rows:
    print(f'  diagnosis id={r[0][:8]}... has_stage2_raw={bool(r[1])} has_per_view={bool(r[2])}')
db.close()
" 2>&1
    fi
fi
