#!/bin/bash
# Restart MammoCoPilot with Phase 4 + DeepSeek + SiliconFlow
echo "Killing old server..."
for pid in $(ps aux | grep 'run_server.py' | grep -v grep | awk '{print $2}'); do
    kill -9 $pid 2>/dev/null && echo "killed $pid"
done
sleep 2

echo "Starting server..."
cd /root/autodl-tmp/work
nohup /root/miniconda3/bin/python run_server.py > /tmp/server.log 2>&1 &
PID=$!
echo "Started PID: $PID"

sleep 5

echo "Health check:"
curl -s http://127.0.0.1:6006/api/v1/health

echo ""
echo "Checking chat endpoint:"
curl -s http://127.0.0.1:6006/openapi.json | /root/miniconda3/bin/python -c "
import json,sys
d = json.load(sys.stdin)
for p in d['paths']:
    if 'chat' in p:
        print(' ', p, list(d['paths'][p].keys()))
"

echo "Done."
