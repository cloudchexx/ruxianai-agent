#!/bin/bash
export DATABASE_URL=sqlite+aiosqlite:///tmp/test.db
export SECRET_KEY=test-secret
export MINIO_ACCESS_KEY=test
export MINIO_SECRET_KEY=test
export PYTHONPATH=/root/autodl-tmp/work
cd /root/autodl-tmp/work
nohup /root/miniconda3/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 > /tmp/server.log 2>&1 &
echo "PID: $!"
sleep 2
cat /tmp/server.log
