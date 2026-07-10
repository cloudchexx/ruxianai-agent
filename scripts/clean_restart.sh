#!/bin/bash
# Clean kill and restart
PID=$(ps aux | grep 'run_server.py' | grep -v grep | awk '{print $2}')
if [ -n "$PID" ]; then
    kill -9 $PID
    echo "killed $PID"
fi
sleep 2
rm -f /tmp/server.log
cd /root/autodl-tmp/work
nohup /root/miniconda3/bin/python run_server.py > /tmp/server.log 2>&1 &
echo "started $!"
sleep 5
curl -s http://127.0.0.1:6006/api/v1/health
echo ""
echo "done"
