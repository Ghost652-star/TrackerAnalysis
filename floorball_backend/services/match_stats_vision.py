"""使用已配置的视觉模型，把比赛技术统计截图转为待确认草稿。"""

from __future__ import annotations

import base64
import json
import re

from openai import OpenAI

from config import settings


_PROMPT = """识别这张篮球比赛技术统计表，只输出 JSON，不要输出解释或 Markdown。
JSON 顶层必须是：
{
  "match":{"matchDate":"YYYY-MM-DD 或空字符串","venue":"","teamAName":"","teamBName":"","teamAScore":0,"teamBScore":0},
  "teamStats":[],
  "playerStats":[{"teamName":"","jerseyNumber":"","playerName":"","nameNeedsReview":false,"minutes":0,"points":0,"rebounds":0,"assists":0,"steals":0,"blocks":0,"twoPt":"命中/出手","threePt":"命中/出手","freeThrow":"命中/出手","defensiveRebounds":0,"offensiveRebounds":0,"potentialAssists":0,"turnovers":0,"usageRatePct":0,"trueShootingPct":0,"plusMinus":0,"efficiency":0}],
  "warnings":[]
}
读取不清的姓名要保留可见文字并设置 nameNeedsReview=true；不要猜测数值。"""


def parse_vision_draft_json(content: str) -> dict:
    """解析视觉模型的 JSON，兼容 ```json 代码块。"""
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("视觉模型未返回可解析的 JSON")
    value = json.loads(text[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("视觉模型返回的统计草稿格式错误")
    return value


def image_to_draft(image_bytes: bytes, mime_type: str) -> dict:
    """调用当前系统配置的 qwen-vl 模型，返回未写库的原始草稿。"""
    if not settings.aliyun_enabled:
        raise ValueError("尚未在系统设置中配置阿里云视觉模型 API Key，无法识别图片")
    encoded = base64.b64encode(image_bytes).decode("ascii")
    client = OpenAI(base_url=settings.ALIYUN_BASE_URL, api_key=settings.ALIYUN_API_KEY)
    response = client.chat.completions.create(
        model=settings.ALIYUN_VL_MODEL,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded}"}},
                {"type": "text", "text": _PROMPT},
            ],
        }],
        temperature=0,
        max_tokens=6000,
    )
    return parse_vision_draft_json(response.choices[0].message.content or "")
