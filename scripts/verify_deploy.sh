#!/bin/bash
echo "=== 验证Python导入 ==="
cd /root/autodl-tmp/work
/root/miniconda3/bin/python -c "
import backend.llm.agent as a
print('agent.py OK - has chat_stream:', hasattr(a.MammoAgent, 'chat_stream'))
"
/root/miniconda3/bin/python -c "
import backend.llm.tools as t
r = t.ToolRegistry()
print('tools.py OK -', len(r.schemas), 'tools')
for s in r.schemas:
    print('  -', s['function']['name'])
"
/root/miniconda3/bin/python -c "
import backend.llm.kb_search as k
print('kb_search.py OK - KnowledgeBase found, has search:', hasattr(k.KnowledgeBase, 'search'))
"
echo ""
echo "=== 测试chat端点 ==="
curl -s -o /dev/null -w "chat/stream endpoint: %{http_code}\n" -X POST http://127.0.0.1:6006/api/v1/studies/nonexistent/chat/stream -H "Content-Type: application/json" -d '{}'
curl -s -o /dev/null -w "images/cam-data endpoint: %{http_code}\n" http://127.0.0.1:6006/api/v1/images/nonexistent/cam-data
echo ""
echo "=== 服务日志(最后5行) ==="
tail -5 /tmp/server.log | grep -v '^$' | grep -v '^\x00'
