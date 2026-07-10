#!/bin/bash
# Extract knowledge sources and build ChromaDB vector store using SiliconFlow API
set -e

echo "=== Building Knowledge Base (SiliconFlow API) ==="

# 1. Extract knowledge sources
mkdir -p /root/autodl-tmp/work/knowledge_sources
rm -rf /root/autodl-tmp/work/knowledge_sources/*
unzip -q /root/autodl-tmp/work/knowledge_sources.zip -d /root/autodl-tmp/work/knowledge_sources/
echo "Sources extracted: $(ls /root/autodl-tmp/work/knowledge_sources/*.md 2>/dev/null | wc -l) md files"

# 2. Set API key (will use settings from .env if available)
export SILICONFLOW_API_KEY="${SILICONFLOW_API_KEY:-sk-jryzppsvsnqjytrtdjsmphwdiwuurnbgclekkxauqsstkjtd}"

# 3. Run build
cd /root/autodl-tmp/work
/root/miniconda3/bin/python build_knowledge_base.py \
    --source-dir /root/autodl-tmp/work/knowledge_sources/ \
    --persist-path /root/autodl-tmp/work/data/knowledge_base/ \
    --verify

echo ""
echo "=== Build Complete ==="
echo "KB path: /root/autodl-tmp/work/data/knowledge_base/"
