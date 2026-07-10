"""Verify Phase 4 Python files parse correctly with Python 3.8 syntax."""
from __future__ import annotations

import ast
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FILES = [
    "backend/llm/__init__.py",
    "backend/llm/agent.py",
    "backend/llm/tools.py",
    "backend/llm/prompts.py",
    "backend/llm/kb_search.py",
    "backend/llm/kb_loader.py",
    "backend/llm/guardrails.py",
    "backend/api/v1/endpoints/chat.py",
    "backend/api/v1/endpoints/reports.py",
    "backend/api/v1/router.py",
    "backend/core/config.py",
    "backend/schemas/conversation.py",
    "backend/schemas/report.py",
    "scripts/build_knowledge_base.py",
]

errors = 0
for f in FILES:
    path = os.path.join(BASE_DIR, f)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            source = fh.read()
        tree = ast.parse(source)
        print("OK: {}".format(f))
    except SyntaxError as e:
        print("ERROR: {} - {}".format(f, e))
        errors += 1
    except FileNotFoundError:
        print("MISSING: {}".format(f))
        errors += 1

print("\n{} files checked, {} errors".format(len(FILES), errors))
sys.exit(0 if errors == 0 else 1)
