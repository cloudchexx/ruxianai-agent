"""Knowledge base search using SiliconFlow cloud embedding API.

Replaces local SentenceTransformer with API-based embeddings.
Uses ChromaDB for vector storage and retrieval.

All I/O (ChromaDB queries + HTTP embedding calls) runs in a thread
via ``run_in_thread`` so the async event loop is never blocked.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import chromadb
import httpx
from chromadb.api.types import Documents, Embeddings

from backend.core.config import settings
from backend.utils.compat import run_in_thread

logger = logging.getLogger(__name__)

# ── SiliconFlow Embedding Function ──────────────────────────

class SiliconFlowEmbeddingFunction:
    """ChromaDB-compatible embedding function using SiliconFlow API.

    Calls the SiliconFlow embeddings endpoint (OpenAI-compatible) to get
    vector embeddings. Supports batching for efficiency.

    The embedding function itself is synchronous (required by ChromaDB's
    ``EmbeddingFunction`` protocol), but it uses ``httpx.Client`` with
    connection pooling, proper timeouts, and retry logic.  When called from
    ``KnowledgeBase.search()`` the entire query runs in a thread executor
    so the event loop is not blocked.
    """

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._dim: Optional[int] = None
        self._client = httpx.Client(timeout=30.0)

    @property
    def dim(self) -> Optional[int]:
        """Embedding dimension (detected on first call)."""
        return self._dim

    def __call__(self, input: List[str]) -> List[List[float]]:
        """Embed a list of texts and return vectors.

        ChromaDB calls this with input: Documents (list of strings),
        expects output: Embeddings (list of list of floats).
        """
        if not input:
            return []

        all_embeddings: List[List[float]] = []
        batch_size = 16  # Process in batches to avoid API limits

        for i in range(0, len(input), batch_size):
            batch = input[i : i + batch_size]
            batch_embeddings = self._embed_batch(batch)
            all_embeddings.extend(batch_embeddings)

            if i + batch_size < len(input):
                time.sleep(0.2)  # Rate limit buffer

        return all_embeddings

    def embed_query(self, text: str) -> List[float]:
        """Embed a single query text."""
        result = self._embed_batch([text])
        return result[0]

    def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Call SiliconFlow API for a batch of texts.

        Uses ``httpx.Client`` with retry (3 attempts, exponential backoff).
        This method is synchronous (ChromaDB requires synchronous EF) and
        runs inside a thread executor when called via ``KnowledgeBase.search()``.
        """
        url = "{}/embeddings".format(self._base_url)

        payload = {
            "model": self._model,
            "input": texts,
            "encoding_format": "float",
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer {}".format(self._api_key),
        }

        max_retries = 3
        for attempt in range(max_retries):
            try:
                resp = self._client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                body = resp.json()

                data = body.get("data", [])
                # Sort by index to maintain order
                data.sort(key=lambda x: x.get("index", 0))
                embeddings = [item["embedding"] for item in data]

                # Detect dimension on first successful call
                if self._dim is None and embeddings:
                    self._dim = len(embeddings[0])
                    logger.info("Embedding dimension: %d", self._dim)

                return embeddings

            except httpx.HTTPStatusError as exc:
                err_body = exc.response.text
                logger.warning(
                    "SiliconFlow API error (attempt %d/%d): %s %s",
                    attempt + 1,
                    max_retries,
                    exc.response.status_code,
                    err_body[:200],
                )
                if attempt == max_retries - 1:
                    raise RuntimeError(
                        "SiliconFlow API returned {}: {}".format(
                            exc.response.status_code, err_body[:300]
                        )
                    )
                time.sleep(2 ** attempt)

            except Exception as exc:
                logger.warning(
                    "SiliconFlow API error (attempt %d/%d): %s",
                    attempt + 1,
                    max_retries,
                    str(exc),
                )
                if attempt == max_retries - 1:
                    raise RuntimeError(
                        "SiliconFlow API failed: {}".format(exc)
                    )
                time.sleep(2 ** attempt)

        raise RuntimeError("SiliconFlow API: max retries exceeded")


# ── Knowledge Base ──────────────────────────────────────────

class KnowledgeBase:
    """乳腺影像知识库 — ChromaDB + SiliconFlow 云嵌入。

    使用 SiliconFlow API (Qwen3-Embedding-4B) 作为嵌入模型，
    ChromaDB 作为向量存储和检索引擎。
    """

    COLLECTION_NAME: str = "mammo_knowledge"

    def __init__(self, persist_path: Optional[str] = None):
        """初始化 ChromaDB 客户端和嵌入函数。

        Args:
            persist_path: ChromaDB 持久化目录。None 使用 settings.KB_PERSIST_PATH。
        """
        from backend.core.config import settings as s

        path = persist_path or s.KB_PERSIST_PATH
        self.client = chromadb.PersistentClient(path=path)

        api_key = s.SILICONFLOW_API_KEY
        if not api_key:
            raise RuntimeError(
                "SILICONFLOW_API_KEY not configured. "
                "Set it in .env or environment variables."
            )

        self.embedding_fn = SiliconFlowEmbeddingFunction(
            api_key=api_key,
            base_url=s.SILICONFLOW_BASE_URL,
            model=s.SILICONFLOW_EMBEDDING_MODEL,
        )

        # Get or create collection with our embedding function
        self.collection = self.client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self.embedding_fn,  # type: ignore[arg-type]
            metadata={"hnsw:space": "cosine"},
        )

        logger.info(
            "KnowledgeBase initialized: %s chunks in '%s'",
            self.collection.count(),
            self.COLLECTION_NAME,
        )

    async def search(
        self,
        query: str,
        source: str = "all",
        k: int = 5,
    ) -> List[Dict[str, Any]]:
        """检索知识库 (async, runs ChromaDB query in a thread).

        Args:
            query: 搜索查询（中文）。
            source: 知识源筛选 (all / birads / cbcs_guideline / ...)。
            k: 返回条数 (最大10)。

        Returns:
            [{"content": str, "metadata": dict, "relevance": float}, ...]
        """
        return await run_in_thread(self._search_sync, query, source, k)

    def _search_sync(
        self,
        query: str,
        source: str = "all",
        k: int = 5,
    ) -> List[Dict[str, Any]]:
        """Synchronous ChromaDB query (runs in thread executor)."""
        where: Optional[Dict[str, str]] = None
        if source != "all":
            where = {"source": source}

        results = self.collection.query(
            query_texts=[query],
            n_results=min(k, 10),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        chunks: List[Dict[str, Any]] = []
        docs = results.get("documents")
        metas = results.get("metadatas")
        dists = results.get("distances")

        if not docs or not docs[0]:
            return []

        for i in range(len(docs[0])):
            chunk: Dict[str, Any] = {
                "content": docs[0][i],
                "metadata": metas[0][i] if metas else {},
                "relevance": 1.0 - (dists[0][i] if dists else 0),
            }
            chunks.append(chunk)

        return chunks

    def format_for_llm(self, chunks: List[Dict[str, Any]]) -> str:
        """将检索结果格式化为 LLM 可读文本。"""
        if not chunks:
            return "未在知识库中找到相关信息。"

        lines: List[str] = ["以下是知识库检索结果:\n"]
        for i, chunk in enumerate(chunks):
            meta = chunk.get("metadata", {})
            src = meta.get("source_label") or meta.get("source", "")
            lines.append(f"[{i+1}] 来源: {src}")
            section = meta.get("section")
            if section:
                lines.append(f"    章节: {section}")
            lines.append(f"    相关性: {chunk.get('relevance', 0):.2f}")
            lines.append(f"    {chunk.get('content', '')}")
            lines.append("")

        return "\n".join(lines)


# ── Lazy singleton ────────────────────────────────────────

_kb: Optional[KnowledgeBase] = None


def get_knowledge_base() -> KnowledgeBase:
    """返回 KnowledgeBase 单例（懒加载）。"""
    global _kb
    if _kb is None:
        _kb = KnowledgeBase()
    return _kb
