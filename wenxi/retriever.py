"""无需 GPU 的混合检索器：BM25 关键词检索 + 字符 n-gram TF-IDF 余弦相似度。"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

_ASCII_RE = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")


def tokenize(text: str) -> List[str]:
    """中英文混合分词：英文按词，中文按相邻两字（bigram）。"""
    if not text:
        return []
    lowered = text.lower()
    tokens = _ASCII_RE.findall(lowered)
    for run in _CJK_RE.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


@dataclass
class SearchHit:
    chunk_id: int
    doc_id: str
    name: str
    format: str
    source_type: str
    source: str
    stored_path: str
    content: str
    page: Optional[int]
    section: str
    score: float
    bm25_norm: float
    cosine: float
    coverage: float
    bm25: float


class HybridRetriever:
    """对一批切块建立内存索引。

    两路得分分别归一化后融合：
      * BM25：擅长命中专有名词、型号、年份等精确词；
      * 字符 bigram TF-IDF 余弦：对中文短句和措辞变化更宽容。
    """

    def __init__(self, chunks: Sequence[dict], k1: float = 1.5, b: float = 0.75):
        self.chunks: List[dict] = list(chunks)
        self.k1 = k1
        self.b = b
        self._doc_len: List[int] = []
        self._doc_terms: List[Counter] = []
        self._postings: Dict[str, List[Tuple[int, int]]] = {}
        self._idf: Dict[str, float] = {}
        self._doc_norm: List[float] = []
        self._avgdl = 1.0
        self._build()

    def _build(self) -> None:
        postings: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        doc_terms: List[Counter] = []
        doc_len: List[int] = []
        for index, chunk in enumerate(self.chunks):
            text = "\n".join(
                [
                    chunk.get("name", "") or "",
                    chunk.get("section", "") or "",
                    chunk.get("content", "") or "",
                ]
            )
            terms = Counter(tokenize(text))
            doc_terms.append(terms)
            doc_len.append(max(1, sum(terms.values())))
            for term, tf in terms.items():
                postings[term].append((index, tf))

        total = len(self.chunks)
        avgdl = (sum(doc_len) / total) if total else 1.0
        idf: Dict[str, float] = {}
        for term, posting in postings.items():
            df = len(posting)
            idf[term] = math.log(1.0 + (total - df + 0.5) / (df + 0.5))
        norms = [0.0] * total
        for term, posting in postings.items():
            weight = idf[term]
            for doc_index, tf in posting:
                norms[doc_index] += (tf * weight) ** 2
        self._postings = dict(postings)
        self._doc_terms = doc_terms
        self._doc_len = doc_len
        self._avgdl = avgdl
        self._idf = idf
        self._doc_norm = [math.sqrt(value) if value > 0 else 1.0 for value in norms]

    def __len__(self) -> int:
        return len(self.chunks)

    def search(self, query: str, k: int = 4, doc_ids: Optional[set[str]] = None) -> List[SearchHit]:
        query_terms = Counter(tokenize(query))
        if not query_terms or not self.chunks:
            return self._fallback_hits(doc_ids, k)
        q_unique = len(query_terms)
        if q_unique == 0:
            return []

        bm25_scores: Dict[int, float] = defaultdict(float)
        cosine_dots: Dict[int, float] = defaultdict(float)
        coverage: Dict[int, int] = defaultdict(int)
        q_weights: Dict[str, float] = {}

        for term, qtf in query_terms.items():
            posting = self._postings.get(term)
            if not posting:
                continue
            idf = self._idf.get(term, 0.0)
            if idf <= 0:
                continue
            q_weights[term] = qtf * idf
            for doc_index, tf in posting:
                denominator = tf + self.k1 * (
                    1.0 - self.b + self.b * self._doc_len[doc_index] / max(self._avgdl, 1e-9)
                )
                bm25_scores[doc_index] += idf * (tf * (self.k1 + 1.0)) / max(denominator, 1e-9)
                cosine_dots[doc_index] += qtf * idf * (tf * idf)
                coverage[doc_index] += 1

        if not bm25_scores:
            return self._fallback_hits(doc_ids, k)
        q_norm_sq = sum(weight * weight for weight in q_weights.values())
        q_norm = math.sqrt(q_norm_sq) or 1.0

        max_bm25 = max(bm25_scores.values()) or 1.0
        candidates: List[Tuple[float, int, float, float, float, float, float]] = []
        for doc_index, bm25 in bm25_scores.items():
            if doc_ids and self.chunks[doc_index].get("doc_id") not in doc_ids:
                continue
            bm25_norm = bm25 / max_bm25
            cosine = cosine_dots[doc_index] / (q_norm * self._doc_norm[doc_index])
            cosine = max(0.0, min(1.0, cosine))
            combined = 0.65 * bm25_norm + 0.35 * cosine
            cov = coverage[doc_index] / float(q_unique)
            candidates.append((combined, doc_index, bm25_norm, cosine, cov, bm25, 0.0))

        if not candidates:
            return self._fallback_hits(doc_ids, k)
        candidates.sort(key=lambda item: (item[0], item[5]), reverse=True)
        results: List[SearchHit] = []
        for combined, doc_index, bm25_norm, cosine, cov, bm25, _ in candidates[:k]:
            chunk = self.chunks[doc_index]
            results.append(
                SearchHit(
                    chunk_id=int(chunk.get("chunk_id", 0) or 0),
                    doc_id=str(chunk.get("doc_id", "")),
                    name=str(chunk.get("name", "") or ""),
                    format=str(chunk.get("format", "") or ""),
                    source_type=str(chunk.get("source_type", "") or ""),
                    source=str(chunk.get("source", "") or ""),
                    stored_path=str(chunk.get("stored_path", "") or ""),
                    content=str(chunk.get("content", "") or ""),
                    page=chunk.get("page"),
                    section=str(chunk.get("section", "") or ""),
                    score=float(combined),
                    bm25_norm=float(bm25_norm),
                    cosine=float(cosine),
                    coverage=float(cov),
                    bm25=float(bm25),
                )
            )
        return results

    def _fallback_hits(self, doc_ids: Optional[set[str]], k: int) -> List[SearchHit]:
        if not doc_ids:
            return []
        results = []
        for index, chunk in enumerate(self.chunks):
            if chunk.get("doc_id") not in doc_ids:
                continue
            results.append(
                SearchHit(
                    chunk_id=int(chunk.get("chunk_id", 0) or 0),
                    doc_id=str(chunk.get("doc_id", "")),
                    name=str(chunk.get("name", "") or ""),
                    format=str(chunk.get("format", "") or ""),
                    source_type=str(chunk.get("source_type", "") or ""),
                    source=str(chunk.get("source", "") or ""),
                    stored_path=str(chunk.get("stored_path", "") or ""),
                    content=str(chunk.get("content", "") or ""),
                    page=chunk.get("page"),
                    section=str(chunk.get("section", "") or ""),
                    score=0.0,
                    bm25_norm=0.0,
                    cosine=0.0,
                    coverage=0.0,
                    bm25=0.0,
                )
            )
            if len(results) >= k:
                break
        return results
