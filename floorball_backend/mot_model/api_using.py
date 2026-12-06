r"""
报告占位符建议生成模块。

多阶段 LLM 管线：
  1. 视觉理解（qwen-vl-plus）：识别报告中的热力图/轨迹图/阵型图等，转为文字描述
  2. 知识库检索（qwen-plus 生成检索词 + text-embedding-v3 向量搜索）：获取相关战术知识
  3. 最终报告生成（glm-5.2）：结合数值数据 + 视觉描述 + 战术知识，生成改进建议

未配置阿里云 `ALIYUN_API_KEY` 时自动降级：
  - 跳过视觉理解阶段
  - 知识库走关键词匹配
  - 报告生成回退到当前激活的 AI provider（`settings.get_active_provider()`）

用法::

    from mot_model.api_using import get_placeholder_suggestions

    placeholder_dict = get_placeholder_suggestions(report_content, "Player", report_dir)
"""

import re
import json
from openai import OpenAI
from config import settings
from services.knowledge_retriever import retrieve_tactics


def get_placeholder_suggestions(report_content, report_type, report_dir=None):
    """根据报告内容和报告类型生成占位符的改进建议，并返回占位符字典。

    多阶段管线：
      1. qwen-vl-plus 看报告中的图片，输出视觉描述（仅在有阿里云 key 时）
      2. 视觉描述 + 数值数据 → qwen-plus 生成检索词 → 向量/关键词搜索战术知识
      3. 视觉描述 + 数值数据 + 战术知识 → 生成最终建议
         （有阿里云 key 用 glm-5.2，否则回退当前激活 provider）

    Args:
        report_content: 已填充图片路径的 Markdown 报告内容
        report_type: "Referee" / "Player" / "Team"
        report_dir: 报告输出目录，用于解析图片相对路径

    Returns:
        dict: 占位符名 → 建议文本
    """
    # 阶段 1：视觉理解——仅在有阿里云 key 时调用，避免无 key 时浪费网络请求
    visual_context = ""
    if settings.aliyun_enabled:
        print("[报告] 阶段1：视觉理解（qwen-vl-plus）...")
        try:
            from services.vision_analyzer import analyze_report_images
            visual_context = analyze_report_images(report_content, report_dir)
        except Exception as e:
            print(f"[报告] 视觉分析失败，继续无视觉模式: {e}")

    # 阶段 2：知识库检索——用视觉描述 + 数值数据生成检索词
    print("[报告] 阶段2：知识库检索...")
    retrieval_input = report_content
    if visual_context:
        retrieval_input = visual_context + "\n\n" + report_content

    report_name = ""
    if report_type == "Referee":
        system_prompt = "请你扮演一个资深软式曲棍球（Floorball）教练员，有丰富的团队比赛执教经验，根据裁判分析报告提供专业的改进建议。"
        report_name = "裁判分析报告"
    elif report_type == "Player":
        system_prompt = "请你扮演一个资深软式曲棍球（Floorball）教练员，有丰富的团队比赛执教经验，根据球员表现分析报告提供专业的比赛节奏总结以及球员特点总结。"
        report_name = "球员表现分析报告"
    elif report_type == "Team":
        system_prompt = "请你扮演一个资深软式曲棍球（Floorball）教练员，有丰富的团队比赛执教经验，根据团队表现分析报告提供专业的改进建议。"
        report_name = "团队表现分析报告"
    else:
        raise ValueError("不支持的报告类型。请选择 '裁判报告'、'球员报告' 或 '团队报告'。")

    tactics_context = retrieve_tactics(report_type, retrieval_input)
    if tactics_context:
        system_prompt += "\n\n以下是相关战术参考知识，请依据报告中的比赛数据分析。引用战术原理时，在相应建议末尾写明资料编号和来源文件名，仅引用下列实际提供的资料：\n" + tactics_context

    # 阶段 3：最终报告生成
    if settings.aliyun_enabled:
        print(f"[报告] 阶段3：报告生成（{settings.ALIYUN_REPORT_MODEL}，阿里云）...")
        client = OpenAI(
            base_url=settings.ALIYUN_BASE_URL,
            api_key=settings.ALIYUN_API_KEY,
        )
        model = settings.ALIYUN_REPORT_MODEL
        max_tokens = 16384  # glm-5.2 有思考模式，需要预留充足的 token
    else:
        provider = settings.get_active_provider()
        if not provider or not provider.get("api_key"):
            raise RuntimeError(
                f"AI provider '{settings._active_provider}' 未配置 API Key，请先在设置中配置。"
            )
        print(f"[报告] 阶段3：报告生成（{provider.get('model')}，provider={provider.get('name')}）...")
        client = OpenAI(
            base_url=provider["base_url"],
            api_key=provider["api_key"],
        )
        model = provider["model"]
        max_tokens = 8192

    # 构建用户消息：数值数据 + 视觉描述
    user_content = f"请根据以下{report_name}生成文档中占位符的内容，每个建议需要包括数值的分析以及表达的含义、表现的总结以及针对性的改进计划，以json格式输出完整内容（键为占位符的内容，值为回答的字符串）：\n{report_content}"

    if visual_context:
        user_content = (
            "以下是 AI 视觉模型对报告中图片的解读，请结合这些视觉分析"
            "和下方报告数据一起进行综合分析：\n\n"
            + visual_context
            + "\n\n---\n\n"
            + user_content
        )

    completion = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        max_tokens=max_tokens,
        temperature=0.7,
    )

    choice = completion.choices[0]
    suggestions = choice.message.content or ""

    # 思考模式：如果 content 为空，从 reasoning_content 中提取
    if not suggestions:
        rc = getattr(choice.message, "reasoning_content", "") or ""
        if rc:
            suggestions = rc
            print(f"[报告] 注意：content 为空，从 reasoning_content ({len(rc)} 字) 提取")

    # 去除 markdown 代码围栏（```json ... ```）
    suggestions = re.sub(r"^```(?:json)?\s*\n?", "", suggestions.strip())
    suggestions = re.sub(r"\n?```\s*$", "", suggestions.strip())

    print(f"[报告] 模型返回 {len(suggestions)} 字, finish_reason={choice.finish_reason}")

    # 初始化占位符字典
    placeholder_dict = {}
    placeholders = re.findall(r'{{\s*(\w+)\s*}}', report_content)
    for placeholder in placeholders:
        placeholder_dict[placeholder] = "暂无"

    # 更新占位符字典中的值
    for placeholder in placeholder_dict:
        pattern = rf'"{placeholder}":\s*"(.*?)"'
        match = re.search(pattern, suggestions, re.DOTALL)
        if match:
            placeholder_dict[placeholder] = match.group(1)
    print(placeholder_dict)
    return placeholder_dict


# 示例调用
if __name__ == "__main__":
    report_content = """

# 🏅 裁判分析报告

## 📂 视频文件基本信息

- **文件名称**：**DHU黑咖vsFOX_1**
- **视频时长**：**96.80s**
- **视频帧率**：**30 FPS**
- **视频尺寸**：**2560x1440**

---
## 📊 数据与分析


### 🎥 裁判1

#### 1️⃣ 总移动距离

- **总移动距离**：**231.56** 米

#### 2️⃣ 视角盲区出现次数

- **盲区次数**：**9** 次

---

## 🧠 总体表现分析

### 🕵️‍♂️ 裁判1

#### 1️⃣ 盲区分析

- **盲区覆盖时间占比**：**0.0031 %**
- **盲区持续时间峰值**：**14 秒**

#### 2️⃣ 位置分布喜好

- **常驻区域范围**：**(11.2, 14.6) - (36.8, 19.8)**
- **密度最大点对**：**(29.09, 20.0)**

---

## 🚀 改进建议

### 🏆 裁判1

{{ 裁判1改进建议 }}
    """

    report_type = "Referee"
    placeholder_dict = get_placeholder_suggestions(report_content, report_type)

    print(json.dumps(placeholder_dict, indent=4, ensure_ascii=False))
