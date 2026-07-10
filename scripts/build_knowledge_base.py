"""Build the MammoCoPilot breast imaging knowledge base.

Usage:
    python scripts/build_knowledge_base.py --source-dir docs/knowledge_sources/

Steps:
    1. Read all .md/.txt files from source_dir
    2. Chunk using MedicalChunker with protected span detection
    3. Embed with BAAI/bge-large-zh-v1.5 via ChromaDB
    4. Persist to data/knowledge_base/
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List

# Disable chromadb telemetry (Python 3.8 compat: posthog uses 3.9+ syntax)
os.environ["ANONYMIZED_TELEMETRY"] = "False"

# Ensure backend is on path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__))))

from backend.llm.kb_loader import MedicalChunker
from backend.llm.kb_search import KnowledgeBase


def infer_source(filename: str) -> Dict[str, Any]:
    """Infer knowledge source metadata from filename."""
    name = filename.lower()
    if "birads" in name:
        return {
            "source": "birads",
            "source_label": "BI-RADS 第5版",
            "language": "zh",
        }
    elif "cbcs" in name or "抗癌" in name or "caca" in name:
        return {
            "source": "cbcs_guideline",
            "source_label": "CBCS 乳腺癌诊治指南",
            "language": "zh",
        }
    elif "卫健委" in name or "nhc" in name:
        return {
            "source": "nhc_guideline",
            "source_label": "卫健委乳腺癌诊疗指南",
            "language": "zh",
        }
    elif "acr" in name:
        return {
            "source": "acr_criteria",
            "source_label": "ACR 适宜性标准",
            "language": "en",
        }
    elif "report" in name or "报告" in name or "ranzcr" in name:
        return {
            "source": "reporting_standard",
            "source_label": "乳腺报告规范",
            "language": "zh",
        }
    elif "screening" in name or "筛查" in name:
        return {
            "source": "screening_standard",
            "source_label": "乳腺癌筛查标准",
            "language": "zh",
        }
    else:
        return {
            "source": "other",
            "source_label": "其他",
            "language": "zh",
        }


def build(source_dir: str, persist_path: str) -> int:
    """Build knowledge base from source documents.

    Args:
        source_dir: Directory containing .md/.txt source documents.
        persist_path: Path for ChromaDB persistent storage.

    Returns:
        Total number of chunks ingested.
    """
    if not os.path.isdir(source_dir):
        print("ERROR: Source directory not found: {}".format(source_dir))
        return 0

    chunker = MedicalChunker()
    kb = KnowledgeBase(persist_path=persist_path)

    total_chunks = 0
    source_files = sorted(
        f for f in os.listdir(source_dir)
        if f.endswith((".md", ".txt", ".MD", ".TXT"))
    )

    if not source_files:
        print("WARNING: No .md or .txt files found in {}".format(source_dir))
        return 0

    for filename in source_files:
        filepath = os.path.join(source_dir, filename)

        with open(filepath, "r", encoding="utf-8") as f:
            text = f.read()

        if not text.strip():
            print("  {} (empty, skipping)".format(filename))
            continue

        # Infer knowledge source metadata
        source_info = infer_source(filename)
        source_info["doc_title"] = filename

        # Chunk the document
        chunks = chunker.chunk_document(text, source_info)
        print("  {}: {} chunks".format(filename, len(chunks)))

        if not chunks:
            continue

        # Add chunk IDs
        base_id = filename.rsplit(".", 1)[0].replace(" ", "_").lower()
        for i, chunk in enumerate(chunks):
            chunk["metadata"]["chunk_id"] = "{}_{:04d}".format(base_id, i)
            chunk["metadata"]["source_file"] = filename

        # Batch ingest (100 per batch)
        batch_size = 100
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            kb.collection.add(
                documents=[c["content"] for c in batch],
                metadatas=[c["metadata"] for c in batch],
                ids=[c["metadata"]["chunk_id"] for c in batch],
            )

        total_chunks += len(chunks)

    print("\n========================================")
    print("Build complete: {} chunks ingested".format(total_chunks))
    print("Persist path: {}".format(os.path.abspath(persist_path)))
    print("========================================")

    return total_chunks


def verify(kb: KnowledgeBase) -> None:
    """Run basic verification queries against the built knowledge base."""
    test_queries: List[Dict[str, Any]] = [
        {
            "query": "BI-RADS 4B 类 特征 毛刺 不规则",
            "expected_source": "birads",
        },
        {
            "query": "乳腺癌 筛查 年龄 频率 推荐",
            "expected_source": "cbcs_guideline",
        },
        {
            "query": "乳腺 影像 报告 规范 评估 分类",
            "expected_source": "reporting_standard",
        },
    ]

    print("\nVerification queries:")
    for tq in test_queries:
        results = kb.search(query=tq["query"], k=3)
        hits = len(results)
        source_match = any(
            r["metadata"].get("source") == tq["expected_source"] for r in results
        )
        status = "+" if source_match and hits > 0 else "!"
        print("  [{}] '{}' -> {} hits, source_match={}".format(
            status, tq["query"][:30], hits, source_match,
        ))
        if results:
            top = results[0]
            print("       top: [{}] relevance={:.2f}".format(
                top["metadata"].get("source_label", ""),
                top.get("relevance", 0),
            ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build MammoCoPilot breast imaging knowledge base"
    )
    parser.add_argument(
        "--source-dir",
        default="docs/knowledge_sources/",
        help="Directory containing knowledge source .md/.txt files",
    )
    parser.add_argument(
        "--persist-path",
        default="data/knowledge_base/",
        help="Path for ChromaDB persistent storage",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run verification queries after build",
    )
    args = parser.parse_args()

    print("Building knowledge base...")
    print("  Source dir: {}".format(os.path.abspath(args.source_dir)))
    print("  Persist path: {}".format(os.path.abspath(args.persist_path)))
    print()

    chunk_count = build(args.source_dir, args.persist_path)

    if chunk_count > 0 and args.verify:
        kb = KnowledgeBase(persist_path=args.persist_path)
        verify(kb)
