from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from langchain.text_splitter import RecursiveCharacterTextSplitter


# 保护模式 — 这些语义单元不应被分割
MEDICAL_PROTECTED_PATTERNS: List[str] = [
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


class MedicalChunker:
    """医学指南自适应分块器。

    专为乳腺影像指南、BI-RADS、CBCS/卫健委规范等医学文档设计。
    支持:
        - 按章节层次分割 (## → ### → ####)
        - 保护证据级别配对 (推荐意见 + 证据级别在同一块)
        - 合并过小的相邻块
    """

    def __init__(self, chunk_size: int = 550, chunk_overlap: int = 50):
        """初始化分块器。

        Args:
            chunk_size: 目标块大小 (tokens 近似值, 中文字符 / 2)。
            chunk_overlap: 块间重叠字符数。
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        # 基础分割器 (节级别)
        self.section_splitter = RecursiveCharacterTextSplitter(
            separators=["\n## ", "\n### ", "\n#### ", "\n\n", "\n", "。", ". "],
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    def chunk_document(
        self,
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """将文档分块, 保留元数据和证据级别配对。

        Args:
            text: 文档全文 (markdown 格式)。
            metadata: 文档级元数据 (source, source_label, doc_title 等)。

        Returns:
            分块列表, 每项包含:
                - content: 块文本
                - metadata: 合并了文档级元数据和章节元数据
        """
        base_meta = metadata or {}

        # Step 1: 按节分割
        sections = self._split_by_section(text)

        # Step 2: 每节内按保护模式分块
        chunks: List[Dict[str, Any]] = []
        for section in sections:
            section_meta = dict(base_meta)
            section_meta.update(section.get("meta", {}))
            section_chunks = self._chunk_section(
                section["text"],
                section_meta,
            )
            chunks.extend(section_chunks)

        # Step 3: 合并过小的相邻块
        chunks = self._merge_small_chunks(chunks)

        # Step 4: 为每个块分配 chunk_id
        for idx, chunk in enumerate(chunks):
            source = chunk["metadata"].get("source", "unknown")
            chunk["metadata"]["chunk_id"] = "{}_chunk_{:04d}".format(source, idx)
            chunk["metadata"]["token_count"] = self._estimate_tokens(chunk["content"])

        return chunks

    def _split_by_section(self, text: str) -> List[Dict[str, Any]]:
        """按 markdown 章节标题分割文档。

        Args:
            text: 文档全文。

        Returns:
            章节列表, 每项含:
                - text: 章节文本
                - meta: 章节元数据 (section, section_level)
        """
        sections: List[Dict[str, Any]] = []

        # 匹配 # ~ #### 标题行
        pattern = r'^(#{1,4})\s+(.+?)$'
        lines = text.split('\n')
        current_section_text: List[str] = []
        current_meta: Dict[str, Any] = {"section": "前言", "section_level": 0}

        for line in lines:
            match = re.match(pattern, line)
            if match:
                # 保存上一节
                if current_section_text:
                    sections.append({
                        "text": "\n".join(current_section_text).strip(),
                        "meta": dict(current_meta),
                    })

                level = len(match.group(1))
                title = match.group(2).strip()
                current_meta = {"section": title, "section_level": level}
                current_section_text = [line]
            else:
                current_section_text.append(line)

        # 最后一节
        if current_section_text:
            sections.append({
                "text": "\n".join(current_section_text).strip(),
                "meta": dict(current_meta),
            })

        # 过滤空节
        return [s for s in sections if s["text"]]

    def _chunk_section(
        self,
        text: str,
        meta: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """单节分块, 保护证据级别配对。

        Args:
            text: 节文本。
            meta: 元数据。

        Returns:
            分块列表。
        """
        protected_spans = self._find_protected_spans(text)

        if not protected_spans:
            # 无保护区域, 直接使用 langchain 分割器
            split_texts = self.section_splitter.split_text(text)
            return [
                {"content": chunk.strip(), "metadata": dict(meta)}
                for chunk in split_texts
                if chunk.strip()
            ]

        # 有保护区域: 按保护区间分割, 确保保护块完整
        chunks: List[Dict[str, Any]] = []
        cursor = 0

        for start, end in protected_spans:
            # 保护区域前的文本
            if start > cursor:
                pre_text = text[cursor:start].strip()
                if pre_text:
                    split_texts = self.section_splitter.split_text(pre_text)
                    for chunk in split_texts:
                        if chunk.strip():
                            chunks.append({
                                "content": chunk.strip(),
                                "metadata": dict(meta),
                            })

            # 保护区域本身 — 保持完整
            protected_content = text[start:end].strip()
            if protected_content:
                chunks.append({
                    "content": protected_content,
                    "metadata": dict(meta),
                })

            cursor = end

        # 剩余文本
        if cursor < len(text):
            post_text = text[cursor:].strip()
            if post_text:
                split_texts = self.section_splitter.split_text(post_text)
                for chunk in split_texts:
                    if chunk.strip():
                        chunks.append({
                            "content": chunk.strip(),
                            "metadata": dict(meta),
                        })

        return chunks

    def _find_protected_spans(self, text: str) -> List[Tuple[int, int]]:
        """查找不可分割的文本区间。

        Args:
            text: 待检查文本。

        Returns:
            排序后的 (start, end) 区间列表。
        """
        spans: List[Tuple[int, int]] = []
        for pattern in MEDICAL_PROTECTED_PATTERNS:
            for match in re.finditer(pattern, text, re.DOTALL):
                spans.append((match.start(), match.end()))
        # 合并重叠区间
        if not spans:
            return []
        spans.sort(key=lambda x: x[0])
        merged: List[Tuple[int, int]] = [spans[0]]
        for start, end in spans[1:]:
            if start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        return merged

    def _merge_small_chunks(
        self,
        chunks: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """合并相邻的小块 (低于 200 tokens)。

        Args:
            chunks: 分块列表。

        Returns:
            合并后的分块列表。
        """
        if not chunks:
            return []

        merged: List[Dict[str, Any]] = []
        buffer: Optional[Dict[str, Any]] = None

        for chunk in chunks:
            token_count = self._estimate_tokens(chunk["content"])
            if token_count < 200:
                if buffer is not None:
                    buffer["content"] += "\n" + chunk["content"]
                else:
                    buffer = chunk
            else:
                if buffer is not None:
                    merged.append(buffer)
                    buffer = None
                merged.append(chunk)

        if buffer is not None:
            merged.append(buffer)

        return merged

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """估算 token 数量 (中文字符 ≈ 2 tokens, 英文 ≈ 1 token)。

        Args:
            text: 文本。

        Returns:
            预估 token 数。
        """
        # 粗略估计: 中文字符按 2, 其他按 1
        count = 0
        for char in text:
            if '\u4e00' <= char <= '\u9fff':
                count += 2
            else:
                count += 1
        return count
