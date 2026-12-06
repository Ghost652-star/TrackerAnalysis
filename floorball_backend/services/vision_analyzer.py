r"""
软式曲棍球视频分析报告的视觉理解模块。

使用 qwen-vl-plus 视觉语言模型对报告中生成的图片（热力图、轨迹图、
速度曲线、阵型图等）进行识别，将视觉模式转化为软式曲棍球战术化的文字描述，
供后续知识库检索和报告生成使用。

流程::

    from services.vision_analyzer import analyze_report_images

    visual_context = analyze_report_images(report_content, report_dir)
    # → "## 视觉分析\n### 裁判1运动轨迹\n球员主要在右翼活动..."

视觉描述会被注入到：
  1. knowledge_retriever.retrieve_tactics()  → 提升检索词质量
  2. api_using.get_placeholder_suggestions() → 提升报告分析深度
"""

import os
import re
import base64
from typing import Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import settings


# ---------------------------------------------------------------------------
# 图片类型识别
# ---------------------------------------------------------------------------

_IMG_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")

# 按 alt 文本关键词分类，顺序 matters：越具体的越靠前
_TYPE_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("speed",       ["速度", "acceleration", "speed"]),
    ("heatmap",     ["热力图", "heatmap", "热点"]),
    ("trajectory",  ["轨迹", "movement", "跑位"]),
    ("formation",   ["阵型", "formation"]),
    ("position",    ["位置变化", "position_change", "相对位置"]),
    ("space",       ["空间利用", "space_usage"]),
    ("transition",  ["攻防转换", "transition"]),
]

# 要跳过的图片类型（如球员切片/裁剪图，无战术价值）
_SKIP_KEYWORDS = ["切片", "crop", "face", "头像"]


def _classify_image(alt_text: str, filename: str) -> Optional[str]:
    """根据 alt 文本和文件名判断图片类型，返回类型名或 None（跳过）。"""
    combined = f"{alt_text} {filename}".lower()

    for kw in _SKIP_KEYWORDS:
        if kw.lower() in combined:
            return None

    for img_type, keywords in _TYPE_KEYWORDS:
        for kw in keywords:
            if kw.lower() in combined:
                return img_type
    return "unknown"


def _detect_entity(alt_text: str) -> str:
    """从 alt 文本中提取实体描述（裁判/球员/队伍）。"""
    if "裁判" in alt_text:
        return "裁判"
    if "队伍" in alt_text:
        return "球队"
    if "球员" in alt_text:
        return "球员"
    return "球员"


# ---------------------------------------------------------------------------
# 问题模板
# ---------------------------------------------------------------------------

_QUESTIONS = {
    "heatmap": (
        "这是一张软式曲棍球{entity}的位置分布热力图。"
        "请用软式曲棍球战术语言描述：1)主要活动区域在球场什么位置（如左翼/右翼/中路/"
        "底线/三分线附近）2)活动是集中还是分散 3)有无明显战术位置特征。100字以内。"
    ),
    "trajectory": (
        "这是一张软式曲棍球{entity}的运动轨迹图。"
        "请描述：1)轨迹主要走向（横向/纵向/对角线）2)覆盖范围大小 3)有无明显跑位"
        "模式（反复折返/集中区域/全场奔袭）。100字以内。"
    ),
    "speed": (
        "这是一张软式曲棍球{entity}的速度与加速度随时间变化曲线图。"
        "请描述：1)最高速度出现在什么时刻 2)有几次明显冲刺 3)整体节奏快还是慢。"
        "100字以内。"
    ),
    "formation": (
        "这是一张软式曲棍球队的阵型图。请描述：1)球员站位分布如何 2)空间拉开是否充分 "
        "3)呈现什么阵型特征（如3-2、2-1-2等）。100字以内。"
    ),
    "position": (
        "这是一张软式曲棍球队的位置变化图。请描述：1)球员相对位置变化情况 2)阵型是否"
        "稳定 3)有无明显的阵型转换。100字以内。"
    ),
    "space": (
        "这是一张软式曲棍球队的空间利用图。请描述：1)球队在场上的空间覆盖情况 2)哪些"
        "区域利用多哪些少 3)空间拉开是否合理。100字以内。"
    ),
    "transition": (
        "这是一张软式曲棍球队的攻防转换图。请描述：1)攻防转换的速度和路径 2)转换效率"
        "如何 3)有无明显的快攻或退防特征。100字以内。"
    ),
    "unknown": (
        "这是一张软式曲棍球分析图。请简要描述图片内容，重点关注与软式曲棍球战术相关的信息。"
        "80字以内。"
    ),
}


# ---------------------------------------------------------------------------
# 图片路径解析
# ---------------------------------------------------------------------------

def _resolve_image_path(raw_path: str, report_dir: Optional[str]) -> Optional[str]:
    """尝试解析图片路径，返回存在的文件路径或 None。"""
    # 去掉可能的 markdown 转义
    path = raw_path.replace("\\", "/").strip()
    if not path:
        return None

    # 尝试的路径列表
    candidates = [path]

    # 如果是相对路径，尝试相对于 report_dir
    if report_dir and not os.path.isabs(path):
        candidates.append(os.path.join(report_dir, path))
        # 也尝试相对于 report_dir 的 imgs 子目录
        candidates.append(os.path.join(report_dir, "imgs", os.path.basename(path)))

    # 尝试相对于 results 目录
    candidates.append(os.path.join(settings.RESULT_DIR, path))
    candidates.append(os.path.join(settings.RESULT_DIR, "imgs", os.path.basename(path)))

    # 尝试仅用文件名在 results 下搜索
    basename = os.path.basename(path)
    if basename:
        candidates.append(os.path.join(settings.RESULT_DIR, basename))

    for cand in candidates:
        if os.path.isfile(cand):
            return os.path.normpath(cand)
    return None


def _encode_image_b64(image_path: str) -> Optional[str]:
    """将图片文件编码为 base64 data URI。"""
    ext = os.path.splitext(image_path)[1].lower().lstrip(".")
    mime_map = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                "webp": "image/webp"}
    mime = mime_map.get(ext, "image/png")
    try:
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return f"data:{mime};base64,{b64}"
    except Exception as e:
        print(f"[视觉] 图片编码失败 {image_path}: {e}")
        return None


# ---------------------------------------------------------------------------
# 解析报告中的图片引用
# ---------------------------------------------------------------------------

_MD_IMG_PATTERN = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")


def _extract_images(report_content: str) -> List[Tuple[str, str, str]]:
    """从 markdown 报告中提取图片引用。

    Returns:
        List of (alt_text, raw_path, image_type) tuples.
    """
    results = []
    for match in _MD_IMG_PATTERN.finditer(report_content):
        alt_text = match.group(1).strip()
        raw_path = match.group(2).strip()
        # 跳过占位符（未填充的模板变量）
        if raw_path.startswith("{{") or "{{" in raw_path:
            continue
        # 跳过非图片扩展名
        ext = os.path.splitext(raw_path)[1].lower()
        if ext not in _IMG_EXTENSIONS:
            continue
        img_type = _classify_image(alt_text, os.path.basename(raw_path))
        if img_type is None:
            continue  # 跳过切片等无战术价值的图片
        results.append((alt_text, raw_path, img_type))
    return results


# ---------------------------------------------------------------------------
# 调用 qwen-vl-plus
# ---------------------------------------------------------------------------

def _analyze_single_image(
    client,
    image_path: str,
    alt_text: str,
    img_type: str,
) -> str:
    """调用 qwen-vl-plus 分析单张图片，返回文字描述。"""
    data_uri = _encode_image_b64(image_path)
    if data_uri is None:
        return ""

    entity = _detect_entity(alt_text)
    question = _QUESTIONS.get(img_type, _QUESTIONS["unknown"]).format(entity=entity)

    try:
        resp = client.chat.completions.create(
            model=settings.ALIYUN_VL_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_uri}},
                    {"type": "text", "text": question},
                ],
            }],
            max_tokens=500,
            temperature=0.2,
        )
        desc = resp.choices[0].message.content.strip()
        if not desc:
            # 某些模型把输出放在 reasoning_content 里
            rc = getattr(resp.choices[0].message, "reasoning_content", "") or ""
            desc = rc.strip()
        return desc
    except Exception as e:
        print(f"[视觉] qwen-vl-plus 分析失败 [{alt_text}]: {e}")
        return ""


# ---------------------------------------------------------------------------
# 公开接口
# ---------------------------------------------------------------------------

def analyze_report_images(
    report_content: str,
    report_dir: Optional[str] = None,
    max_workers: int = 4,
) -> str:
    """分析报告中的所有图片，返回拼接好的视觉描述文本。

    Args:
        report_content: Markdown 报告内容（图片路径已填充）
        report_dir: 报告输出目录，用于解析相对路径
        max_workers: 并发调用 qwen-vl-plus 的线程数

    Returns:
        拼接好的视觉分析文本，可直接注入 LLM prompt。无图片或全部
        失败时返回空字符串。
    """
    images = _extract_images(report_content)
    if not images:
        print("[视觉] 报告中未找到可分析的图片")
        return ""

    # 解析路径，过滤掉不存在的
    valid_images: List[Tuple[str, str, str, str]] = []  # (alt, path, type, resolved)
    for alt_text, raw_path, img_type in images:
        resolved = _resolve_image_path(raw_path, report_dir)
        if resolved:
            valid_images.append((alt_text, raw_path, img_type, resolved))
        else:
            print(f"[视觉] 图片文件不存在，跳过: {raw_path}")

    if not valid_images:
        print("[视觉] 没有可用的图片文件")
        return ""

    print(f"[视觉] 共 {len(valid_images)} 张图片待分析，开始调用 qwen-vl-plus...")

    from openai import OpenAI
    client = OpenAI(
        base_url=settings.ALIYUN_BASE_URL,
        api_key=settings.ALIYUN_API_KEY,
    )

    results: Dict[str, str] = {}  # alt_text → description
    results_lock = {}  # 用于保持顺序

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_info = {}
        for alt_text, raw_path, img_type, resolved in valid_images:
            future = executor.submit(
                _analyze_single_image, client, resolved, alt_text, img_type
            )
            future_to_info[future] = (alt_text, img_type)

        for future in as_completed(future_to_info):
            alt_text, img_type = future_to_info[future]
            try:
                desc = future.result()
                if desc:
                    results[alt_text] = desc
                    print(f"[视觉] [OK] {alt_text}: {desc[:60]}...")
            except Exception as e:
                print(f"[视觉] [FAIL] {alt_text} 异常: {e}")

    if not results:
        return ""

    # 按原始顺序拼接
    parts = ["## 视觉分析（由 qwen-vl-plus 对报告图片的解读）\n"]
    for alt_text, raw_path, img_type in images:
        if alt_text in results:
            parts.append(f"### {alt_text}")
            parts.append(results[alt_text])
            parts.append("")

    visual_text = "\n".join(parts)
    print(f"[视觉] 视觉分析完成，共描述 {len(results)} 张图片")
    return visual_text


# ---------------------------------------------------------------------------
# 独立测试
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # 用 results 目录下已有的图片测试
    test_report = """
### 🎥 裁判1

![裁判1运动轨迹](imgs/entity_1_movement.png)

#### 2️⃣ 位置分布热力图

![裁判1位置分布热力图](imgs/entity_1_heatmap.png)
"""
    import sys
    sys.stdout.reconfigure(encoding="utf-8")

    # 尝试找到实际的 results 子目录
    result_base = settings.RESULT_DIR
    test_dir = None
    if os.path.isdir(result_base):
        for d in os.listdir(result_base):
            sub = os.path.join(result_base, d, "imgs")
            if os.path.isdir(sub):
                test_dir = os.path.join(result_base, d)
                break

    if test_dir:
        print(f"使用测试目录: {test_dir}")
        result = analyze_report_images(test_report, report_dir=test_dir)
        print(result if result else "(无结果)")
    else:
        print("未找到含图片的 results 子目录，跳过测试")
