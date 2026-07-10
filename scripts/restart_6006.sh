#!/bin/bash
pkill -9 -f uvicorn 2>/dev/null || true
sleep 2

export DATABASE_URL=sqlite+aiosqlite:////tmp/mammo_test.db
export SECRET_KEY=test-secret
export MINIO_ACCESS_KEY=test
export MINIO_SECRET_KEY=test
export PYTHONPATH=/root/autodl-tmp/work
cd /root/autodl-tmp/work

/root/miniconda3/bin/python init_db.py

nohup /root/miniconda3/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 6006 > /tmp/server.log 2>&1 &
echo "Started PID: ${!}"
sleep 3
curl -s http://127.0.0.1:6006/api/v1/health
echo ""
curl -s http://127.0.0.1:6006/api/v1/studies
echo ""
