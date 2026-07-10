# RAG 知识库设计规范 v1.0

## 1. 概述

为了让 DeepSeek V4 Flash (通用 LLM) 在乳腺钼靶领域给出专业回答, 需要自建 RAG (检索增强生成) 知识库。Agent 通过 `search_knowledge_base` 工具查询知识库后, 结合诊断数据进行推理。

### 核心价值

| 问题 | 纯通用 LLM | + RAG 知识库 |
|------|-----------|-------------|
| BI-RADS 4A vs 4B 的区别 | 可能混淆 | 精确引用 BI-RADS 第5版标准 |
| 簇状钙化的分级 | 可能不准确 | 引用 CBCS 指南分级标准 |
| 报告术语规范 | 不符合国内规范 | 对齐卫健委乳腺报告规范 |
| "为什么这个判断?" | 可能编造理由 | 基于指南证据级别回答 |

---

## 2. 技术栈

| 组件 | 选择 | 理由 |
|------|------|------|
| 向量数据库 | **ChromaDB** (embedded mode) | 零依赖, Python 3.8 兼容, 嵌入式进程内运行 |
| 嵌入模型 | **BAAI/bge-large-zh-v1.5** | 中文检索 SOTA (C-MTEB 70.46), 1024 维 |
| 重排序 | **BAAI/bge-reranker-large** (可选) | 提升检索精度, 对 top-20 二次打分 |
| 分块策略 | 层次化自适应分块 | 保留医学指南推荐-证据配对 |
| 存储 | `./data/knowledge_base/` | 持久化到本地磁盘 |
| **HTTP 客户端** | **httpx** (异步, 连接池) | 替代 urllib, 不阻塞事件循环 |

### 为什么不用其他方案

- **FAISS**: 纯库, 无 CRUD/元数据过滤, 需要自己管持久化
- **Qdrant**: 需要 Docker/外部服务, AutoDL 环境不便
- **LanceDB**: 不如 ChromaDB 生态成熟, metadata 过滤较弱
- **OpenAI Embedding**: API 成本, 隐私风险, 中文效果不如 BGE

---

## 3. 知识源

### 3.1 核心知识源 (必须入库)

| # | 知识源 | 语言 | 内容 | 预估分块数 | 优先级 |
|---|--------|------|------|-----------|--------|
| 1 | BI-RADS 第5版 Atlas (乳腺影像报告和数据系统) | 中文 + EN | 乳腺X线术语词典 (肿块/钙化/不对称/结构扭曲 形态描述 + 分类标准) | ~2000 | 🔴 最高 |
| 2 | 中国抗癌协会乳腺癌诊治指南与规范 (CBCS 2024/2025) | 中文 | 筛查→诊断→治疗全路径, 含钼靶适应证、BI-RADS解读、报告规范 | ~3000 | 🔴 最高 |
| 3 | 国家卫健委乳腺癌诊疗指南 (2022年版) | 中文 | 国家标准化诊疗规范, 含影像学检查规范 | ~1500 | 🔴 最高 |
| 4 | ACR Appropriateness Criteria — Breast Imaging | EN | 乳腺影像检查适宜性标准 (何时用钼靶/超声/MRI/活检) | ~800 | 🟡 高 |
| 5 | 乳腺X线检查报告规范 (中国) | 中文 | 标准化报告结构、术语对齐、BI-RADS 评估分类 | ~500 | 🟡 高 |

### 3.2 补充知识源

| # | 知识源 | 用途 | 优先级 |
|---|--------|------|--------|
| 6 | ACR BI-RADS 乳腺密度分类 (ACR a/b/c/d) | 密度评估参考 | 🟢 中 |
| 7 | NCCN Breast Cancer Screening & Diagnosis v1.2025 | 美国筛查标准对比 | 🟢 中 |
| 8 | 中国女性乳腺癌筛查标准 T/CHS 101-2022 | 中国筛查年龄区间 | 🟢 中 |
| 9 | 乳腺影像学术语中英文对照表 | 翻译一致性 | 🟢 中 |
| 10 | EUSOBI 乳腺密度评估指南 | 欧洲标准参考 | 🔵 低 |

### 3.3 知识源获取方式

| 来源 | 获取方式 |
|------|---------|
| BI-RADS 第5版 | ACR 官方出版物, 中文版由中国放射学出版社发行, 需购买或从合作机构获取 PDF |
| CBCS 指南 | 中国抗癌协会官网 (caca.org.cn) 下载, 或 《中国癌症杂志》 发表版本 |
| 卫健委指南 | 国家卫健委官网 (nhc.gov.cn) 搜索"乳腺癌诊疗指南"免费下载 |
| ACR Appropriateness | ACR 官网搜索免费获取 |
| NCCN Guidelines | NCCN 官网免费注册后下载 |
| 乳腺报告规范 | 中华放射学杂志 / 中国知网 |

### 3.4 知识源格式处理

```
源文件格式:
  PDF (*.pdf)         → pdfplumber 提取文本 + 表格
  网页 (*.html)       → webfetch → markdown
  纯文本 (*.txt/.md)  → 直接读取
```

---

## 4. 分块策略

### 4.1 核心原则

**医学指南的关键约束**: 推荐意见与其证据级别 (LoC/LoR) 必须保存在同一个块中, 分离会导致 RAG 给出不完整的证据链。

### 4.2 层次化自适应分块

```
文档结构树
  ├── 章 (第X章)                    → 作为 Level-1 metadata
  │   ├── 节 (X.X)                  → 作为 Level-2 metadata
  │   │   ├── 推荐意见 + 证据级别    → NEVER SPLIT HERE
  │   │   │   └── 注释/说明          → 附加到父推荐意见
  │   │   └── 段落                   → 分割点 (如果超限)
  │   └── 表格 (BI-RADS 分类表等)   → 保持完整 (除非 >1000 tokens)
  └── 附录
```

### 4.3 分块参数

| 参数 | 值 | 说明 |
|------|-----|------|
| 目标块大小 | 500-600 tokens | 含完整推荐+证据+注释 |
| 最小块 | 200 tokens | 防止碎片 |
| 最大块 | 1000 tokens | 超过则强制分段 (仅在表格场景) |
| 重叠 | 50 tokens | 边界连续性 |
| 分割顺序 | 节边界 → 段落 → 句子 | 尊重文档层次 |

### 4.4 保护模式 (不受分割的语义单元)

```python
MEDICAL_PROTECTED_PATTERNS = [
    # 中文证据级别 (不可分割)
    r"（[推荐|证据|共识][级别|等级]?[：:]\s*[A-D1-4][类级]?）",
    r"建议[:：].*?（证据[级别|等级]",
    r"推荐意见[:：]\d+.*?（[推荐|证据]",
    
    # 英文证据级别 (不可分割)
    r"\(Lo[CcRr]\s*[A-D1-4]\)",
    r"Level\s+of\s+[Ee]vidence[:：]\s*[A-D]",
    
    # BI-RADS 描述符配对 (不可分割)
    r"BI-RADS\s*[0-6][类级].*?(?=\n\n|\Z)",

    # 表格头 (不可分割)
    r"(表|Table)\s*\d+[\.:：].*?\n\|.*?\|",
]
```

### 4.5 实现参考

```python
# backend/llm/kb_loader.py

from typing import List, Dict, Any
from langchain.text_splitter import RecursiveCharacterTextSplitter
import re

class MedicalChunker:
    """医学指南自适应分块器"""
    
    def __init__(self, chunk_size=550, chunk_overlap=50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        
        # 基础分割器 (节级别)
        self.section_splitter = RecursiveCharacterTextSplitter(
            separators=["\n## ", "\n### ", "\n#### ", "\n\n", "\n", "。", ". "],
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    
    def chunk_document(
        self, text: str, metadata: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        将文档分块, 保留元数据和证据级别配对。
        
        Returns:
            List of {"content": str, "metadata": dict}
        """
        # Step 1: 按节分割
        sections = self._split_by_section(text)
        
        # Step 2: 每节内按保护模式分块
        chunks = []
        for section in sections:
            section_chunks = self._chunk_section(
                section["text"], 
                {**metadata, **section["meta"]}
            )
            chunks.extend(section_chunks)
        
        # Step 3: 合并过小的相邻块
        chunks = self._merge_small_chunks(chunks)
        
        return chunks
    
    def _split_by_section(self, text: str) -> List[Dict]:
        """按章节标题分割"""
        pattern = r'(?:^|\n)(#{1,3}\s+.+?)(?=\n#{1,3}\s+|$)'
        # ... 实现细节 ...
        pass
    
    def _chunk_section(self, text: str, meta: Dict) -> List[Dict]:
        """单节分块, 保护证据级别配对"""
        # 找到所有保护区域
        protected_spans = self._find_protected_spans(text)
        
        # 在保护区域周围分割
        # ... 实现细节 ...
        pass
    
    def _find_protected_spans(self, text: str) -> List[tuple]:
        """查找不可分割的文本区间"""
        spans = []
        for pattern in MEDICAL_PROTECTED_PATTERNS:
            for match in re.finditer(pattern, text, re.DOTALL):
                spans.append((match.start(), match.end()))
        return sorted(spans, key=lambda x: x[0])
    
    def _merge_small_chunks(self, chunks: List[Dict]) -> List[Dict]:
        """合并相邻小块 (同节、同级标题)"""
        merged = []
        buffer = None
        for chunk in chunks:
            token_count = len(chunk["content"]) // 2  # 中文字符 ≈ 2 tokens
            if token_count < 200 and buffer:
                buffer["content"] += "\n" + chunk["content"]
            elif token_count < 200:
                buffer = chunk
            else:
                if buffer:
                    merged.append(buffer)
                    buffer = None
                merged.append(chunk)
        if buffer:
            merged.append(buffer)
        return merged
```

---

## 5. 嵌入与存储

### 5.1 ChromaDB 初始化

```python
# backend/llm/kb_search.py

import chromadb
from chromadb.utils import embedding_functions
from typing import List, Dict, Optional

class KnowledgeBase:
    """乳腺影像知识库 — ChromaDB + BGE 嵌入"""
    
    COLLECTION_NAME = "mammo_knowledge"
    EMBEDDING_MODEL = "BAAI/bge-large-zh-v1.5"
    
    def __init__(self, persist_path: str = "./data/knowledge_base"):
        self.client = chromadb.PersistentClient(path=persist_path)
        
        self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=self.EMBEDDING_MODEL,
            device="cpu",  # AutoDL GPU 运行 CV 模型, embedding 走 CPU
        )
        
        self.collection = self.client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
    
    def search(
        self,
        query: str,
        source: str = "all",
        k: int = 5,
    ) -> List[Dict]:
        """
        检索知识库
        
        Args:
            query: 搜索查询 (中文)
            source: 知识源筛选 (all/birads/cbcs_guideline/...)
            k: 返回结果数
        
        Returns:
            [{"content": str, "metadata": dict, "relevance": float}, ...]
        """
        where = None
        if source != "all":
            where = {"source": source}
        
        results = self.collection.query(
            query_texts=[query],
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        
        # 格式化返回
        chunks = []
        for i in range(len(results["documents"][0])):
            chunks.append({
                "content": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "relevance": 1.0 - results["distances"][0][i],  # cosine distance → similarity
            })
        
        return chunks
    
    def format_for_llm(self, chunks: List[Dict]) -> str:
        """将检索结果格式化为 LLM 可读文本"""
        if not chunks:
            return "未在知识库中找到相关信息。"
        
        lines = ["以下是知识库检索结果:\n"]
        for i, chunk in enumerate(chunks):
            meta = chunk["metadata"]
            lines.append(f"[{i+1}] 来源: {meta.get('source_label', meta.get('source', ''))}")
            if meta.get("section"):
                lines.append(f"    章节: {meta['section']}")
            lines.append(f"    相关性: {chunk['relevance']:.2f}")
            lines.append(f"    {chunk['content']}")
            lines.append("")
        
        return "\n".join(lines)
```

### 5.2 元数据设计

每个分块存入 ChromaDB 时携带以下元数据:

```python
{
    "source": "birads",                    # 知识源ID
    "source_label": "BI-RADS 第5版",        # 知识源中文名
    "section": "第3章 乳腺X线术语-肿块",     # 所属章节
    "section_level": 2,                    # 章节层级
    "language": "zh",                      # 语言
    "guideline_version": "2024",           # 指南版本
    "doc_title": "BI-RADS Atlas 5th Edition",
    "chunk_id": "birads_ch3_mass_012",     # 唯一分块ID
    "token_count": 520,                    # 预估 token 数
}
```

### 5.3 重排序 (可选, 提升精度)

```python
class Reranker:
    """BGE 重排序器 — 对 ChromaDB 初步结果二次打分"""
    
    def __init__(self):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self.model = AutoModelForSequenceClassification.from_pretrained(
            "BAAI/bge-reranker-large"
        )
        self.tokenizer = AutoTokenizer.from_pretrained(
            "BAAI/bge-reranker-large"
        )
    
    def rerank(self, query: str, chunks: List[Dict], top_k: int = 5) -> List[Dict]:
        """重排序, 取 top-k"""
        if len(chunks) <= top_k:
            return chunks
        
        pairs = [[query, c["content"]] for c in chunks]
        inputs = self.tokenizer(
            pairs, padding=True, truncation=True, 
            max_length=512, return_tensors="pt"
        )
        scores = self.model(**inputs).logits.squeeze(-1).tolist()
        
        # 更新分数并排序
        for i, score in enumerate(scores):
            chunks[i]["rerank_score"] = score
        
        chunks.sort(key=lambda x: x.get("rerank_score", 0), reverse=True)
        return chunks[:top_k]
```

---

## 6. 知识库构建流程

### 6.1 构建流程

```
┌────────────┐    ┌────────────┐    ┌────────────┐    ┌────────────┐
│ 收集文档    │ → │ 格式转换    │ → │ 分块嵌入    │ → │ 入库验证    │
│            │    │            │    │            │    │            │
│ PDF/HTML   │    │ Markdown   │    │ chunk +    │    │ 抽样检索   │
│ 购买+下载   │    │ 结构化文本  │    │ embed      │    │ 人工评估    │
└────────────┘    └────────────┘    └────────────┘    └────────────┘
```

### 6.2 入库脚本

```python
# scripts/build_knowledge_base.py

"""
构建知识库:
1. 读取 docs/knowledge_sources/ 下的所有 .md 文件
2. 使用 MedicalChunker 分块
3. 使用 ChromaDB + bge-large-zh-v1.5 嵌入
4. 保存到 data/knowledge_base/

用法:
    python scripts/build_knowledge_base.py --source-dir docs/knowledge_sources/
"""

import os
import sys
sys.path.insert(0, '.')
from backend.llm.kb_loader import MedicalChunker
from backend.llm.kb_search import KnowledgeBase

def build(source_dir: str, persist_path: str):
    chunker = MedicalChunker()
    kb = KnowledgeBase(persist_path=persist_path)
    
    total_chunks = 0
    
    for filename in os.listdir(source_dir):
        if not filename.endswith('.md'):
            continue
        
        filepath = os.path.join(source_dir, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            text = f.read()
        
        # 推断知识源
        source_info = infer_source(filename)
        
        # 分块
        chunks = chunker.chunk_document(text, source_info)
        
        # 批量嵌入 (每批 100 条)
        batch_size = 100
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i+batch_size]
            kb.collection.add(
                documents=[c["content"] for c in batch],
                metadatas=[c["metadata"] for c in batch],
                ids=[c["metadata"]["chunk_id"] for c in batch],
            )
        
        total_chunks += len(chunks)
        print(f"  {filename}: {len(chunks)} chunks")
    
    print(f"\n总计: {total_chunks} chunks 已入库")
    print(f"存储路径: {persist_path}")

def infer_source(filename: str) -> dict:
    """从文件名推断知识源"""
    name = filename.lower()
    if 'birads' in name:
        return {"source": "birads", "source_label": "BI-RADS 第5版"}
    elif 'cbcs' in name or '抗癌' in name:
        return {"source": "cbcs_guideline", "source_label": "CBCS 乳腺癌诊治指南"}
    elif '卫健委' in name or 'nhc' in name:
        return {"source": "nhc_guideline", "source_label": "卫健委乳腺癌诊疗指南"}
    elif 'acr' in name:
        return {"source": "acr_criteria", "source_label": "ACR 适宜性标准"}
    elif 'report' in name or '报告' in name:
        return {"source": "reporting_standard", "source_label": "乳腺报告规范"}
    else:
        return {"source": "other", "source_label": "其他"}

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", default="docs/knowledge_sources/")
    parser.add_argument("--persist-path", default="data/knowledge_base/")
    args = parser.parse_args()
    build(args.source_dir, args.persist_path)
```

---

## 7. Agent 集成

### 7.1 ToolRegistry 注册

```python
# backend/llm/tools.py

from backend.llm.kb_search import KnowledgeBase

class ToolRegistry:
    def __init__(self):
        self.kb = KnowledgeBase()
        self._tools = {
            "search_knowledge_base": self._search_knowledge_base,
            # ... 其他工具
        }
    
    @property
    def schemas(self) -> List[Dict]:
        """返回所有工具的 OpenAI function calling schema"""
        return [
            TOOL_SEARCH_KB,       # 见 06-nl-interaction.md §4.1
            TOOL_GET_LESION,
            TOOL_GET_DIAGNOSIS,
            TOOL_RENDER_ROI,
            TOOL_COMPARE_VIEWS,
            TOOL_MEASURE,
            TOOL_GENERATE_REPORT,
        ]
    
    async def execute(self, name: str, args: Dict) -> Any:
        handler = self._tools.get(name)
        if not handler:
            return {"error": f"未知工具: {name}"}
        return await handler(**args)
    
    async def _search_knowledge_base(
        self, query: str, source: str = "all", k: int = 5, **kwargs
    ) -> str:
        """RAG 检索, 返回格式化文本"""
        chunks = self.kb.search(query=query, source=source, k=k)
        return self.kb.format_for_llm(chunks)
```

### 7.2 知识库懒加载

```python
# 与 diagnosis 模型相同的懒加载模式
_kb: Optional[KnowledgeBase] = None

def get_knowledge_base() -> KnowledgeBase:
    global _kb
    if _kb is None:
        _kb = KnowledgeBase()
    return _kb
```

---

## 8. 依赖与环境

### Python 依赖

```bash
pip install chromadb sentence-transformers transformers pypdf2 pdfplumber
```

### Python 3.8 兼容性

所有依赖与 Python 3.8 兼容:
- `chromadb>=0.4.0` → ✅
- `sentence-transformers>=2.2.0` → ✅
- `transformers>=4.30.0` → ✅

### 资源占用

| 组件 | 内存 | 磁盘 |
|------|------|------|
| bge-large-zh-v1.5 (嵌入) | ~1.3 GB | ~1.3 GB |
| bge-reranker-large (可选) | ~1.2 GB | ~1.2 GB |
| ChromaDB (10K chunks × 1024d) | ~200 MB | ~40 MB |

**总计**: ~2.5 GB 内存 (嵌入模型) + ~40 MB 磁盘 (向量库)
**AutoDL RTX 4080 SUPER 32GB**: 两个 CV 模型 (~485MB) + LLM 不部署本地 + 嵌入走 CPU → 充裕

---

## 9. 验证与维护

### 检索质量评估

```python
# 用预定义的 QA 对评估检索质量
TEST_QUERIES = [
    {
        "query": "BI-RADS 4B 类的特征有哪些",
        "expected_sources": ["birads"],
        "expected_terms": ["毛刺", "不规则", "恶性概率"],
    },
    {
        "query": "乳腺X线筛查的推荐年龄和频率",
        "expected_sources": ["cbcs_guideline", "nhc_guideline"],
        "expected_terms": ["40岁", "每1-2年"],
    },
    # ... 更多测试
]

def evaluate_retrieval(kb, test_queries, k=5):
    """评估检索质量: recall@k, precision@k"""
    # ...
```

### 知识库更新流程

1. 新版指南发布 → 下载 PDF
2. 转换为 markdown (`docs/knowledge_sources/`)
3. 运行 `python scripts/build_knowledge_base.py`
4. 验证检索质量
5. 重启服务 (懒加载自动刷新)

---

## 12. Phase 5 新增知识源

| # | 文件 | 内容 | 字数 |
|---|------|------|------|
| 1 | `birads_5th_chinese_lexicon.md` | BI-RADS 第5版中文完整词典 (乳腺构成 a-d + 肿块 + 钙化 10+4 种 + 结构扭曲 + 不对称 4 型 + 伴随征象) | ~3500 |
| 2 | `birads_5th_assessment_categories.md` | BI-RADS 0-6 完整评估分类 + 4A/4B/4C 子分级 + 10 个临床场景 | ~2500 |
| 3 | `differential_diagnosis_mammography.md` | 良恶性鉴别诊断速查表 (肿块/钙化/结构扭曲) + 恶性钙化三不均质法则 + 6 种高危影像组合 | ~2800 |
| 4 | `cbcs_2025_imaging_guidelines.md` | CBCS 2025 影像诊断规范 (钼靶/超声/MRI/活检/MDT/AI 定位) | ~3200 |

> 总计新增 ~12,000 字，可产生约 150 个新分块。
