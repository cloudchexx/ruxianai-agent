#!/bin/bash
echo "=== 1. 检查 diagnosis.py 中 stage2_raw 保存逻辑 ==="
grep -n "stage2_raw\|stage1_per_view" /root/autodl-tmp/work/backend/api/v1/endpoints/diagnosis.py | head -20

echo ""
echo "=== 2. 检查 Diagnosis 模型是否有 stage2_raw 列 ==="
grep -n "stage2_raw\|stage1_per_view" /root/autodl-tmp/work/backend/models/diagnosis.py | head -10

echo ""
echo "=== 3. 检查 images/cam-data 端点 ==="
grep -n "stage2_raw\|cam-data" /root/autodl-tmp/work/backend/api/v1/endpoints/images.py | head -15

echo ""
echo "=== 4. 查最近一条诊断记录中的 stage2_raw ==="
/root/miniconda3/bin/python -c "
import sys, os
sys.path.insert(0, '/root/autodl-tmp/work')
os.chdir('/root/autodl-tmp/work')
from backend.db.session import async_session_factory
from backend.models.diagnosis import Diagnosis
import asyncio, json

async def check():
    async with async_session_factory() as sess:
        from sqlalchemy import select, text
        # Check if columns exist
        result = await sess.execute(text(\"PRAGMA table_info(diagnoses)\"))
        cols = {row[1]: row for row in result.fetchall()}
        print('=== diagnosis 表列 ===')
        for c in sorted(cols.keys()):
            print(f'  {c}')
        
        has_raw = 'stage2_raw' in cols
        print(f'stage2_raw 列存在: {has_raw}')
        
        # Get latest diagnosis
        result = await sess.execute(
            select(Diagnosis).order_by(Diagnosis.created_at.desc()).limit(1)
        )
        diag = result.scalars().first()
        if diag:
            print(f'最新诊断: id={diag.id}')
            print(f'  stage2_raw 是否为None: {diag.stage2_raw is None}')
            if diag.stage2_raw:
                keys = list(diag.stage2_raw.keys()) if isinstance(diag.stage2_raw, dict) else 'not dict'
                print(f'  stage2_raw keys: {keys}')
            print(f'  stage1_per_view 是否为None: {diag.stage1_per_view is None}')
            if diag.stage1_per_view:
                print(f'  stage1_per_view: {diag.stage1_per_view}')
        else:
            print('无诊断记录')

asyncio.run(check())
" 2>&1

echo ""
echo "=== 5. 测试 cam-data 端点 ==="
# Get the first image ID
IMAGE_ID=$(/root/miniconda3/bin/python -c "
import sys, os
sys.path.insert(0, '/root/autodl-tmp/work')
os.chdir('/root/autodl-tmp/work')
from backend.db.session import async_session_factory
from backend.models.image import Image
from sqlalchemy import select
import asyncio
async def main():
    async with async_session_factory() as sess:
        result = await sess.execute(select(Image.id).limit(1))
        img_id = result.scalars().first()
        print(img_id if img_id else 'none')
asyncio.run(main())
" 2>&1)

echo "Image ID: $IMAGE_ID"
if [ "$IMAGE_ID" != "none" ] && [ -n "$IMAGE_ID" ]; then
    curl -s http://127.0.0.1:6006/api/v1/images/$IMAGE_ID/cam-data | /root/miniconda3/bin/python -c "import sys,json; d=json.load(sys.stdin); print('cam keys:', list(d.get('cam',{}).keys()) if d.get('cam') else 'no cam'); print('has dffdg_scores:', bool(d.get('dffdg_scores'))); print('asymmetry_score:', d.get('asymmetry_score'))" 2>&1
else
    echo "No images found in database"
fi
