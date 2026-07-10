#!/bin/bash
echo "=== 1. 查找正确的 session 导入 ==="
grep -n "def.*session\|async.*session\|Session\|engine" /root/autodl-tmp/work/backend/db/session.py | head -10

echo ""
echo "=== 2. 直接查 SQLite 数据库 ==="
/root/miniconda3/bin/python -c "
import sqlite3, json, os
db_path = '/root/autodl-tmp/work/data/mammocopilot.db'
# Also try alternate paths
alt_paths = [
    db_path,
    '/root/autodl-tmp/work/mammocopilot.db',
    '/root/autodl-tmp/data/mammocopilot.db',
]
found = None
for p in alt_paths:
    if os.path.exists(p):
        found = p
        break
if not found:
    # search
    import subprocess
    result = subprocess.run(['find', '/root/autodl-tmp', '-name', '*.db', '-type', 'f'], capture_output=True, text=True)
    print('Found db files:')
    print(result.stdout[:500])
    exit()

print('DB path:', found)
conn = sqlite3.connect(found)
cursor = conn.cursor()

# Check columns in diagnoses table
cursor.execute('PRAGMA table_info(diagnoses)')
cols = {row[1]: row for row in cursor.fetchall()}
print('diagnoses 表列:')
for c in sorted(cols.keys()):
    print(f'  {c} ({cols[c][2]})')

# Check if stage2_raw exists
if 'stage2_raw' in cols:
    cursor.execute('SELECT id, stage2_raw IS NOT NULL as has_raw, stage1_per_view IS NOT NULL as has_per_view FROM diagnoses ORDER BY id DESC LIMIT 5')
    rows = cursor.fetchall()
    print()
    print('最近5条诊断 stage2_raw:')
    for r in rows:
        print(f'  id={r[0]} stage2_raw={r[1]} stage1_per_view={r[2]}')
    
    # Check content of most recent with data
    cursor.execute('SELECT id, stage2_raw FROM diagnoses WHERE stage2_raw IS NOT NULL ORDER BY id DESC LIMIT 1')
    row = cursor.fetchone()
    if row:
        d = json.loads(row[1])
        print(f'  最新带数据诊断 id={row[0]}, keys={list(d.keys())}')
        if 'cam_heatmaps' in d:
            print(f'    cam_heatmaps views: {list(d[\"cam_heatmaps\"].keys())}')
else:
    print()
    print('ERROR: stage2_raw 列不存在!')

# Check if there are any images
cursor.execute('SELECT COUNT(*) FROM images')
img_count = cursor.fetchone()[0]
print(f'\nimages 表记录数: {img_count}')

if img_count > 0:
    cursor.execute('SELECT id, storage_path FROM images LIMIT 3')
    for r in cursor.fetchall():
        print(f'  image: id={r[0]} path={r[1]}')
    
    # Test cam-data endpoint with first image
    cursor.execute('SELECT id FROM images LIMIT 1')
    img_id = cursor.fetchone()[0]
    print(f'\n=== 测试 GET /images/{img_id}/cam-data ===')
    
conn.close()
" 2>&1

echo ""
echo "=== 3. 用实际 image ID 测试 endpoint ==="
IMG_ID=$(/root/miniconda3/bin/python -c "
import sqlite3, os
for p in ['/root/autodl-tmp/work/data/mammocopilot.db', '/root/autodl-tmp/work/mammocopilot.db', '/root/autodl-tmp/data/mammocopilot.db']:
    if os.path.exists(p):
        conn = sqlite3.connect(p)
        cur = conn.cursor()
        cur.execute('SELECT id FROM images LIMIT 1')
        r = cur.fetchone()
        if r: 
            print(r[0])
        conn.close()
        break
" 2>&1)

if [ -n "$IMG_ID" ]; then
    echo "Testing image: $IMG_ID"
    RAW_RESP=$(curl -s -w "\n%{http_code}" http://127.0.0.1:6006/api/v1/images/$IMG_ID/cam-data 2>&1)
    HTTP_CODE=$(echo "$RAW_RESP" | tail -1)
    BODY=$(echo "$RAW_RESP" | head -n -1)
    echo "HTTP code: $HTTP_CODE"
    echo "Response body (first 500 chars):"
    echo "$BODY" | head -c 500
else
    echo "No images in DB"
fi
