"""根据软式曲棍球报告上下文规划多条知识库查询。"""

import json


_FALLBACK_QUERIES = {
    "Player": (
        "球员跑动距离和高强度时间如何解读",
        "球员位置职责与典型失误",
        "针对短板的训练方法",
    ),
    "Team": (
        "区域防守的站位与轮转",
        "由守转攻的快速反击",
        "体能分配与换人节奏",
    ),
    "Referee": (
        "裁判盲区如何产生和减少",
        "双裁判对角站位原则",
        "裁判跑动距离与活动范围如何解读",
    ),
}


def plan_queries(report_type, analysis_text, chunks, retriever):
    fallback = list(_FALLBACK_QUERIES.get(report_type, _FALLBACK_QUERIES["Team"]))
    analysis_text = analysis_text.strip()
    if analysis_text:
        fallback.append(analysis_text[:1500])
    if retriever is None:
        return fallback

    topics = "、".join(dict.fromkeys(chunk["file"].removesuffix(".md") for chunk in chunks))
    if len(analysis_text) > 5000:
        analysis_text = analysis_text[:1500] + "\n…\n" + analysis_text[-3500:]
    prompt = (
        f"为软式曲棍球（Floorball）的 {report_type} 分析报告规划知识库查询。"
        "围绕报告里有数据或图表支持的现象，提出三条涵盖不同方面的简短中文查询。"
        "只输出 JSON 对象，例如 {\"queries\": [\"如何解读球员活动范围\"]}。"
        f"\n知识库主题：{topics}"
        f"\n报告上下文：\n{analysis_text}"
    )
    try:
        response = retriever.client.chat.completions.create(
            model=retriever.llm_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=500,
        )
        raw = response.choices[0].message.content or ""
        planned = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])["queries"]
        if isinstance(planned, list):
            queries = dict.fromkeys(query.strip()[:100] for query in planned if isinstance(query, str) and query.strip())
            if queries:
                return list(queries)[:3]
    except Exception as exc:
        print(f"[知识库] 查询规划失败，使用规则查询: {type(exc).__name__}")
    return fallback
