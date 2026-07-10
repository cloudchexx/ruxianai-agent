#!/bin/bash
# Deploy updated backend: kill old server, extract new code, restart
set -e

echo "=== Killing old uvicorn ==="
pkill -9 -f uvicorn 2>/dev/null || true
sleep 1

echo "=== Extracting new backend ==="
rm -rf /root/autodl-tmp/work/backend
unzip -q -o /root/autodl-tmp/work/backend.zip -d /root/autodl-tmp/work/backend

echo "=== Starting server ==="
nohup /root/miniconda3/bin/python /root/autodl-tmp/work/run_server.py > /tmp/server.log 2>&1 &
sleep 4

echo "=== Health check ==="
curl -s http://127.0.0.1:6006/api/v1/health
echo ""
echo "=== Done ==="
