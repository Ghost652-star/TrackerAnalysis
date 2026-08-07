r"""
篮球战术知识库检索接口。

多阶段 RAG 检索流程：
  1. 视觉理解（qwen-vl-plus，在 api_using.py 中完成）：将热力图/轨迹图转为文字描述
  2. LLM 生成检索词（qwen-plus）：从视觉描述 + 数值数据中提取战术关键词
  3. 向量搜索（text-embedding-v3）：与知识库文档做余弦相似度匹配
  4. 结果注入报告生成 prompt（glm-5.2）

如果阿里云 API 不可用，自动降级为关键词匹配。

用法::

    from services.knowledge_retriever import retrieve_tactics

    context = retrieve_tactics(
        report_type="Player",
        analysis_text="球员速度高，左翼集中，防守偏弱",
    )
"""

import os
import re
import json
import glob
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
        sections = re.split(r"\n(?=#{2,3}\s)", content)
        for section in sections:
            section = section.strip()
            if not section or len(section) < 30:
                continue
            title_match = re.match(r"^#{1,3}\s+(.+)$", section)
            title = title_match.group(1).strip() if title_match else fname
            chunks.append({
                "title": title,
                "file": fname,
                "text": section,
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
        )
        self.llm_model = settings.ALIYUN_LLM_MODEL
        self.embed_model = settings.ALIYUN_EMBED_MODEL

        # 加载并向量化知识库
        self.chunks = _get_chunks()
        self._embeddings: Optional[np.ndarray] = None
        self._index_to_chunk: List[int] = []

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
            for item in resp.data:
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

        prompt = f"""你是一个篮球战术分析师。以下是一份{type_desc}分析报告的数据摘要。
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
    "快攻": ["快攻", "过渡进攻", "转换", "一传", "退防"],
    "突破": ["突破", "渗透", "突分", "驱动", "中路"],
    "投篮": ["投篮", "急停", "三分", "中距离", "外线"],
    "挡拆": ["挡拆", "掩护", "顺下", "外弹", "覆盖", "drop", "switch", "blitz", "ice"],
    "传切": ["传切", "切入", "空切", "give and go"],
    "空间": ["空间", "站位", "定位", "拉开", "地板平衡"],
    "单打": ["隔离", "单打", "错位", "iso"],
    "篮板": ["篮板", "冲抢", "卡位"],
    "联防": ["联防", "2-3", "3-2", "区域", "zone"],
    "人盯人": ["人盯人", "盯人", "man-to-man", "追防"],
    "换防": ["换防", "switch", "错位"],
    "紧逼": ["紧逼", "全场", "压迫", "press"],
    "协防": ["协防", "帮助", "轮转", "补防", "help"],
    "站位": ["站位", "位置", "分布", "区域"],
    "移动": ["移动", "跑位", "脚步", "closeout", "滑步"],
    "速度": ["速度", "快攻", "转换", "节奏"],
    "热力图": ["热力图", "位置", "区域", "分布", "站位"],
    "距离": ["距离", "移动", "跑动"],
    "节奏": ["节奏", "时间管理", "时钟", "慢下来", "加快"],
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
    # 未配置阿里云 key 时直接走关键词匹配，避免无效的网络请求
    if not settings.aliyun_enabled:
        chunks = _keyword_retrieve(
            _extract_keywords(report_type, analysis_text), top_k=top_k
        )
    else:
        chunks = _retrieve_dashscope(report_type, analysis_text, top_k)

    if not chunks:
        return ""

    parts = ["## 战术知识库参考\n"]
    for chunk in chunks:
        parts.append(f"### {chunk['title']}（来源：{chunk['file']}）\n")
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
