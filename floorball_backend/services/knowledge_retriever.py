"""为软式曲棍球报告检索战术知识，支持混合召回和可选重排。"""

import os
import re
import json
import glob
import math
from collections import Counter, defaultdict
from functools import lru_cache
from urllib.request import Request, urlopen
from typing import List, Dict, Optional

import numpy as np
from config import settings

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_KB_DIR = os.path.join(_BASE_DIR, "..", "knowledge_base")


# ---------------------------------------------------------------------------
# 文档加载与分块
# ---------------------------------------------------------------------------

def _load_kb_chunks() -> List[Dict[str, str]]:
    """读取 knowledge_base/ 下所有 .md 文件，按 ## 标题分块。"""
    chunks: List[Dict[str, str]] = []
    pattern = os.path.join(_KB_DIR, "*.md")
    for md_path in sorted(glob.glob(pattern)):
        fname = os.path.basename(md_path)
        if fname == "README.md":
            continue
        with open(md_path, encoding="utf-8") as f:
            content = f.read()
        metadata = {}
        frontmatter = re.match(r"^---\n(.*?)\n---\n", content, re.S)
        if frontmatter:
            header = frontmatter.group(1)
            content = content[frontmatter.end():]
            metadata = dict(
                (key.strip(), value.strip())
                for line in header.splitlines()
                if ":" in line
                for key, value in [line.split(":", 1)]
            )
        sections = re.split(r"\n(?=#{2,3}\s)", content)
        for section in sections:
            section = section.strip()
            if not section or len(section) < 30:
                continue
            title_match = re.match(r"^#{1,3}\s+(.+)$", section, re.M)
            title = title_match.group(1).strip() if title_match else fname
            chunks.append({
                "title": title,
                "file": fname,
                "text": section,
                "labels": " ".join(metadata.get(key, "") for key in ("tags", "roles", "metrics", "scene")),
            })
    return chunks


_CHUNKS: Optional[List[Dict[str, str]]] = None


def _get_chunks() -> List[Dict[str, str]]:
    global _CHUNKS
    if _CHUNKS is None:
        _CHUNKS = _load_kb_chunks()
    return _CHUNKS


def reload_kb():
    """重新加载知识库（新增文档后调用）。"""
    global _CHUNKS, _DASHSCOPE_RETRIEVER
    _CHUNKS = None
    _DASHSCOPE_RETRIEVER = None
    _bm25_index.cache_clear()


# ---------------------------------------------------------------------------
# 阿里云 DashScope 向量检索器
# ---------------------------------------------------------------------------

class DashScopeRetriever:
    """使用阿里云 DashScope 的 LLM + Embedding 实现的向量检索器。

    流程：
      1. 初始化时将知识库所有 chunk 向量化并缓存
      2. 检索时先让 LLM（qwen-plus）从报告内容生成检索词
      3. 用检索词的向量与知识库向量做余弦相似度匹配
    """

    def __init__(self):
        from openai import OpenAI
        from config import settings

        self.client = OpenAI(
            base_url=settings.ALIYUN_BASE_URL,
            api_key=settings.ALIYUN_API_KEY,
            timeout=15,
            max_retries=0,
        )
        self.llm_model = settings.ALIYUN_LLM_MODEL
        self.embed_model = settings.ALIYUN_EMBED_MODEL

        # 加载并向量化知识库
        self.chunks = _get_chunks()
        self._embeddings: Optional[np.ndarray] = None

    def _ensure_embeddings(self):
        """将所有 chunk 向量化，结果缓存在内存中。"""
        if self._embeddings is not None:
            return

        texts = [c["text"][:2000] for c in self.chunks]  # 截断过长文本
        all_vecs: List[List[float]] = []

        # DashScope embedding 每次最多 10 条输入
        batch_size = 10
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            resp = self.client.embeddings.create(
                model=self.embed_model,
                input=batch,
            )
            for item in sorted(resp.data, key=lambda item: item.index):
                all_vecs.append(item.embedding)

        self._embeddings = np.array(all_vecs, dtype=np.float32)
        # 归一化，后续点积即为余弦相似度
        norms = np.linalg.norm(self._embeddings, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self._embeddings = self._embeddings / norms
        print(f"[知识库] 已向量化 {len(self.chunks)} 个片段，维度 {self._embeddings.shape[1]}")

    def _embed_query(self, text: str) -> np.ndarray:
        """将单条查询文本向量化并归一化。"""
        resp = self.client.embeddings.create(
            model=self.embed_model,
            input=text,
        )
        vec = np.array(resp.data[0].embedding, dtype=np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec

    def generate_queries(self, report_type: str, analysis_text: str) -> List[str]:
        """让 LLM 从报告内容中生成战术检索词。"""
        type_desc = {
            "Referee": "裁判",
            "Player": "球员个人",
            "Team": "团队整体",
        }.get(report_type, "比赛")

        prompt = f"""你是软式曲棍球（Floorball）战术分析师。以下是一份{type_desc}分析报告的数据摘要。
请从中提取出 3-5 个适合检索战术知识库的关键词或短语，用于查找相关战术改进建议。

要求：
- 每个检索词独占一行，不要编号
- 检索词应体现报告中的关键战术特征（如移动模式、位置分布、速度特点等）
- 用中文，简洁准确

报告摘要：
{analysis_text[:1500]}

检索词："""

        try:
            resp = self.client.chat.completions.create(
                model=self.llm_model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.3,
            )
            raw = resp.choices[0].message.content.strip()
            # 某些模型把输出放在 reasoning_content 里（如 glm-5.2 思考模式）
            if not raw:
                rc = getattr(resp.choices[0].message, "reasoning_content", "") or ""
                raw = rc.strip()
            # 按行分割，清理
            queries = [
                line.strip().lstrip("12345.-、） )")
                for line in raw.split("\n")
                if line.strip() and len(line.strip()) > 1
            ]
            # 限制 5 个
            queries = queries[:5]
            print(f"[知识库] LLM 生成检索词: {queries}")
            return queries if queries else [analysis_text[:100]]
        except Exception as e:
            print(f"[知识库] LLM 生成检索词失败: {e}，使用原文回退")
            return [analysis_text[:200]]

    def rank_vectors(self, query: str, limit: int) -> list[int]:
        self._ensure_embeddings()
        scores = self._embeddings @ self._embed_query(query)
        return [int(i) for i in np.argsort(-scores)[:limit] if scores[i] > 0.25]

    def search(self, query: str, top_k: int = 6) -> List[Dict[str, str]]:
        """用单条查询做向量检索，返回最相关的 top_k 个 chunk。"""
        self._ensure_embeddings()
        qvec = self._embed_query(query)
        # 余弦相似度（已归一化，点积即相似度）
        scores = self._embeddings @ qvec
        # 取 top_k
        top_indices = np.argsort(-scores)[:top_k]
        results = []
        for idx in top_indices:
            if scores[idx] > 0.3:  # 相似度阈值
                chunk = self.chunks[idx]
                results.append({
                    "title": chunk["title"],
                    "file": chunk["file"],
                    "text": chunk["text"],
                    "score": float(scores[idx]),
                })
        return results

    def search_multi(self, queries: List[str], top_k: int = 6) -> List[Dict[str, str]]:
        """多条查询合并检索，去重后返回 top_k 个最相关的 chunk。"""
        self._ensure_embeddings()
        # 每条查询取 top_k*2，然后合并去重取 top_k
        all_hits: Dict[int, float] = {}  # chunk_index -> best_score
        for q in queries:
            qvec = self._embed_query(q)
            scores = self._embeddings @ qvec
            top_indices = np.argsort(-scores)[:top_k * 2]
            for idx in top_indices:
                score = float(scores[idx])
                if score < 0.25:
                    continue
                if idx not in all_hits or score > all_hits[idx]:
                    all_hits[idx] = score

        # 按最高分排序
        ranked = sorted(all_hits.items(), key=lambda x: -x[1])[:top_k]
        results = []
        for idx, score in ranked:
            chunk = self.chunks[idx]
            results.append({
                "title": chunk["title"],
                "file": chunk["file"],
                "text": chunk["text"],
                "score": score,
            })
        return results


# ---------------------------------------------------------------------------
# 关键词匹配（降级方案）
# ---------------------------------------------------------------------------

_REPORT_KEYWORDS: Dict[str, List[str]] = {
    "Referee": ["裁判", "盲区", "站位", "视角", "覆盖", "观察", "移动"],
    "Player": ["球员", "速度", "轨迹", "热力图", "移动", "位置", "距离", "加速"],
    "Team": ["团队", "阵型", "区域", "联防", "进攻", "防守", "配合", "站位"],
}

_TACTIC_KEYWORD_MAP = {
    "快攻": ["反击", "攻防转换", "推进", "回防"],
    "压迫": ["前场压迫", "逼抢", "包夹", "抢断"],
    "射门": ["射门", "球门", "门前", "封堵"],
    "传球": ["传球", "接应", "无球跑位", "弱侧"],
    "防守": ["防守", "区域", "轮转", "补位"],
    "站位": ["站位", "位置", "盲区", "覆盖"],
    "移动": ["移动", "跑位", "速度", "活动范围"],
    "距离": ["距离", "移动", "跑动", "体能"],
    "节奏": ["节奏", "换人", "体能", "转换"],
}


def _extract_keywords(report_type: str, analysis_text: str) -> List[str]:
    keywords: List[str] = []
    keywords.extend(_REPORT_KEYWORDS.get(report_type, []))
    text_lower = analysis_text.lower()
    for trigger, related in _TACTIC_KEYWORD_MAP.items():
        if trigger in text_lower or trigger in analysis_text:
            keywords.extend(related)
    seen = set()
    result = []
    for kw in keywords:
        if kw not in seen:
            seen.add(kw)
            result.append(kw)
    return result


def _score_chunk(chunk: Dict[str, str], keywords: List[str]) -> int:
    text_lower = chunk["text"].lower()
    title_lower = chunk["title"].lower()
    score = 0
    for kw in keywords:
        kw_lower = kw.lower()
        count = text_lower.count(kw_lower)
        if count > 0:
            score += count
            if kw_lower in title_lower:
                score += 3
    return score


def _keyword_retrieve(keywords: List[str], top_k: int = 6) -> List[Dict[str, str]]:
    chunks = _get_chunks()
    scored = [(_score_chunk(c, keywords), c) for c in chunks]
    scored = [(s, c) for s, c in scored if s > 0]
    scored.sort(key=lambda x: -x[0])
    return [{"title": c["title"], "file": c["file"], "text": c["text"]}
            for _, c in scored[:top_k]]


# ---------------------------------------------------------------------------
# 检索器初始化
# ---------------------------------------------------------------------------

_DASHSCOPE_RETRIEVER: Optional[DashScopeRetriever] = None


def _get_dashscope_retriever() -> Optional[DashScopeRetriever]:
    """懒加载 DashScope 检索器，失败时返回 None 以降级。"""
    global _DASHSCOPE_RETRIEVER
    if _DASHSCOPE_RETRIEVER is not None:
        return _DASHSCOPE_RETRIEVER
    try:
        _DASHSCOPE_RETRIEVER = DashScopeRetriever()
        print("[知识库] DashScope 向量检索器已就绪")
        return _DASHSCOPE_RETRIEVER
    except Exception as e:
        print(f"[知识库] DashScope 检索器初始化失败，降级为关键词匹配: {e}")
        return None


# ---------------------------------------------------------------------------
# 公开接口
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list[str]:
    try:
        import jieba
    except ImportError:
        # 无分词库时仍可用中文二字词和拉丁字母词做本地召回。
        tokens = []
        for term in re.findall(r"[一-龥]+|[a-z0-9]+", text.lower()):
            if re.fullmatch(r"[一-龥]{2,}", term):
                tokens.extend(term[i:i + 2] for i in range(len(term) - 1))
            else:
                tokens.append(term)
        return tokens
    return [word for word in jieba.lcut(text.lower()) if word.isalnum()]


@lru_cache(maxsize=1)
def _bm25_index(texts: tuple[str, ...]):
    counts = [Counter(_tokenize(text)) for text in texts]
    lengths = [sum(words.values()) for words in counts]
    avg_length = sum(lengths) / len(lengths) if any(lengths) else 1.0
    postings = defaultdict(list)
    for index, words in enumerate(counts):
        for word, frequency in words.items():
            postings[word].append((index, frequency))
    return postings, lengths, avg_length


def _rank_keywords(query: str, texts: tuple[str, ...], limit: int) -> list[int]:
    postings, lengths, avg_length = _bm25_index(texts)
    scores = defaultdict(float)
    for word in sorted(set(_tokenize(query))):
        matches = postings.get(word, ())
        idf = math.log1p((len(texts) - len(matches) + 0.5) / (len(matches) + 0.5))
        for index, frequency in matches:
            norm = 1.5 * (0.25 + 0.75 * lengths[index] / avg_length)
            scores[index] += idf * frequency * 2.5 / (frequency + norm)
    return sorted(scores, key=lambda index: (-scores[index], index))[:limit]


def _fuse_rankings(rankings: list[list[int]]) -> list[int]:
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, index in enumerate(ranking, start=1):
            scores[index] += 1 / (60 + rank)
    return sorted(scores, key=lambda index: -scores[index])


def _rerank(query: str, texts: list[str], limit: int) -> list[int]:
    base_url = settings.ALIYUN_RERANK_BASE_URL or settings.ALIYUN_BASE_URL.split("/compatible-mode")[0]
    request = Request(
        base_url.rstrip("/") + "/api/v1/services/rerank/text-rerank/text-rerank",
        data=json.dumps({
            "model": settings.ALIYUN_RERANK_MODEL,
            "input": {"query": query, "documents": texts},
            "parameters": {"return_documents": False, "top_n": limit},
        }).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.ALIYUN_API_KEY}",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=15) as response:
        results = json.load(response)["output"]["results"]
    return [
        item["index"] for item in sorted(results, key=lambda item: -item["relevance_score"])
        if type(item["index"]) is int and 0 <= item["index"] < len(texts)
    ]


def _retrieve_hybrid(report_type, analysis_text, top_k, retriever):
    from services.report_planner import plan_queries

    chunks = retriever.chunks if retriever else _get_chunks()
    if not chunks:
        return []
    queries = plan_queries(report_type, analysis_text, chunks, retriever)
    texts = tuple(f"{chunk['text']} {chunk['labels']}" for chunk in chunks)
    pool_limit = max(20, top_k)
    rankings = []
    vector_available = retriever is not None
    for query in queries:
        keywords = _rank_keywords(query, texts, pool_limit)
        vectors = []
        if vector_available:
            try:
                vectors = retriever.rank_vectors(query, pool_limit)
            except Exception as exc:
                print(f"[知识库] 向量召回失败，继续关键词检索: {type(exc).__name__}")
                vector_available = False
        rankings.append(_fuse_rankings([keywords, vectors]))

    candidates = _fuse_rankings(rankings)[:pool_limit]
    if retriever and settings.RAG_RERANK and candidates:
        try:
            query = "；".join(queries)
            ranked = _rerank(query, [texts[i][:2000] for i in candidates], min(top_k, len(candidates)))
            candidates = list(dict.fromkeys([candidates[i] for i in ranked] + candidates))
        except Exception as exc:
            print(f"[知识库] 重排失败，保留融合排序: {type(exc).__name__}")
    return [chunks[index] for index in candidates[:top_k]]


def retrieve_tactics(
    report_type: str,
    analysis_text: str,
    top_k: int = 6,
) -> str:
    """检索与视频分析结果相关的战术知识，返回拼接好的上下文文本。

    流程：
      1. 尝试用 DashScope 向量检索（LLM 生成检索词 → 向量搜索）
      2. 失败则降级为关键词匹配

    Args:
        report_type: 报告类型 "Referee" / "Player" / "Team"
        analysis_text: 视频分析结果的文本
        top_k: 返回的文档片段数量

    Returns:
        拼接好的战术参考文本，可直接注入 LLM prompt。无匹配时返回空字符串。
    """
    if top_k <= 0:
        return ""
    if settings.RAG_ENABLED:
        retriever = _get_dashscope_retriever() if settings.aliyun_enabled else None
        try:
            chunks = _retrieve_hybrid(report_type, analysis_text, top_k, retriever)
        except Exception as exc:
            print(f"[知识库] 混合检索失败，继续原有检索: {type(exc).__name__}")
            chunks = []
        if chunks:
            return _format_context(chunks)
    if settings.aliyun_enabled:
        chunks = _retrieve_dashscope(report_type, analysis_text, top_k)
    else:
        chunks = _keyword_retrieve(_extract_keywords(report_type, analysis_text), top_k=top_k)
    return _format_context(chunks)


def _format_context(chunks):

    if not chunks:
        return ""

    parts = ["## 战术知识库参考\n"]
    for index, chunk in enumerate(chunks, start=1):
        parts.append(f"### 资料{index} · {chunk['title']}（来源：{chunk['file']}）\n")
        parts.append(chunk["text"])
        parts.append("")
    return "\n".join(parts)


def _retrieve_dashscope(
    report_type: str,
    analysis_text: str,
    top_k: int = 6,
) -> List[Dict[str, str]]:
    """使用 DashScope 向量检索；失败时降级为关键词匹配。"""
    retriever = _get_dashscope_retriever()

    if retriever is not None:
        try:
            # LLM 驱动检索：先生成检索词，再多查询向量搜索
            queries = retriever.generate_queries(report_type, analysis_text)
            chunks = retriever.search_multi(queries, top_k=top_k)
        except Exception as e:
            print(f"[知识库] 向量检索失败，降级为关键词匹配: {e}")
            chunks = _keyword_retrieve(
                _extract_keywords(report_type, analysis_text), top_k=top_k
            )
    else:
        chunks = _keyword_retrieve(
            _extract_keywords(report_type, analysis_text), top_k=top_k
        )

    # 返回 chunk 列表，由 retrieve_tactics 统一拼接格式
    return chunks


# ---------------------------------------------------------------------------
# 独立测试
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    test_text = """
    球员1总移动距离231.56米，最大速度6.2m/s，平均速度2.1m/s。
    热力图显示主要活动区域在左翼三分线附近，常驻区域(11.2, 14.6)-(36.8, 19.8)。
    加速度峰值3.5m/s²，比赛中多次高速突破。
    """
    result = retrieve_tactics("Player", test_text)
    print(result[:3000] if result else "(无匹配)")
    print(f"\n--- 共检索到 {result.count('###')} 个片段 ---")
