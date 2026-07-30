from openai import OpenAI
import re
import json
from config import settings


def get_placeholder_suggestions(report_content, report_type):
    """
    根据报告内容和报告类型生成占位符的改进建议，并返回占位符字典。

    Args:
        report_content (str): 裁判分析报告的内容。
        report_type (str): 报告类型，支持 "裁判报告"、"球员报告"、"团队报告"。

    Returns:
        dict: 包含占位符及其对应值的字典。
    """
    # 读取当前激活的 AI provider
    provider = settings.get_active_provider()
    if not provider or not provider.get("api_key"):
        raise RuntimeError(
            f"AI provider '{settings._active_provider}' 未配置 API Key，请先在设置中配置。"
        )

    # 初始化 AI 客户端（所有 OpenAI 兼容厂商通用）
    client = OpenAI(
        base_url=provider["base_url"],
        api_key=provider["api_key"],
    )
    report_name = ""
    # 根据报告类型设置系统提示
    if report_type == "Referee":
        system_prompt = "请你扮演一个资深地板球教练员，有丰富的团队比赛执教经验，根据裁判分析报告提供专业的改进建议。"
        report_name = "裁判分析报告"
    elif report_type == "Player":
        system_prompt = "请你扮演一个资深地板球教练员，有丰富的团队比赛执教经验，根据球员表现分析报告提供专业的比赛节奏总结以及球员特点总结。"
        report_name = "球员表现分析报告"
    elif report_type == "Team":
        system_prompt = "请你扮演一个资深地板球教练员，有丰富的团队比赛执教经验，根据团队表现分析报告提供专业的改进建议。"
        report_name = "团队表现分析报告"
    else:
        raise ValueError("不支持的报告类型。请选择 '裁判报告'、'球员报告' 或 '团队报告'。")

    # 调用 AI API 生成改进建议
    completion = client.chat.completions.create(
        model=provider["model"],  # 使用配置的模型名
        messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": f"请根据以下{report_name}生成文档中占位符的内容，每个建议需要包括数值的分析以及表达的含义、表现的总结以及针对性的改进计划，以json格式输出完整内容（键为占位符的内容，值为回答的字符串）：\n{report_content}"
            }
        ],
        max_tokens=8192  # 增加生成的最大长度
    )

    # 提取生成的建议
    suggestions = completion.choices[0].message.content

    # 初始化占位符字典
    placeholder_dict = {}
    placeholders = re.findall(r'{{\s*(\w+)\s*}}', report_content)
    for placeholder in placeholders:
        placeholder_dict[placeholder] = "暂无"  # 默认值为 "暂无"

    # 更新占位符字典中的值
    for placeholder in placeholder_dict:
        # 构建正则表达式，搜索占位符对应的值
        pattern = rf'"{placeholder}":\s*"(.*?)"'
        match = re.search(pattern, suggestions)
        if match:
            placeholder_dict[placeholder] = match.group(1)  # 更新字典中的值
    print(placeholder_dict)
    return placeholder_dict


# 示例调用
if __name__ == "__main__":
    # 裁判分析报告内容
    report_content = """

# 🏅 裁判分析报告

## 📂 视频文件基本信息

- **文件名称**：**DHU黑咖vsFOX_1**
- **视频地址**：[点击查看视频](D:\lessons\3A\AIPractice\code/input/DHU黑咖vsFOX_1.mp4)
- **视频时长**：**96.80s**
- **视频帧率**：**30 FPS**
- **视频尺寸**：**2560x1440**

---
## 📊 数据与分析


### 🎥 裁判1

![裁判1切片]({{ ref1_img }})

#### 1️⃣ 运动轨迹

![裁判1运动轨迹](D:\lessons\3A\AIPractice\code/output/DHU黑咖vsFOX_1/imgs/entity_1_movement.png)

#### 2️⃣ 位置分布热力图

![裁判1位置分布热力图](D:\lessons\3A\AIPractice\code/output/DHU黑咖vsFOX_1/imgs/entity_1_heatmap.png)

#### 3️⃣ 总移动距离

- **总移动距离**：**231.56** 米

#### 4️⃣ 视角盲区出现次数

- **盲区次数**：**9** 次
- **描述**：裁判1的视角没有覆盖所有场员超过1秒的次数。

---

### 🎥 裁判2

![裁判2切片]({{ ref2_img }})

#### 1️⃣ 运动轨迹

![裁判2运动轨迹](D:\lessons\3A\AIPractice\code/output/DHU黑咖vsFOX_1/imgs/entity_9_movement.png)

#### 2️⃣ 位置分布热力图

![裁判2位置分布热力图](D:\lessons\3A\AIPractice\code/output/DHU黑咖vsFOX_1/imgs/entity_9_heatmap.png)

#### 3️⃣ 总移动距离

- **总移动距离**：**744.26** 米

#### 4️⃣ 视角盲区出现次数

- **盲区次数**：**12** 次
- **描述**：裁判2的视角没有覆盖所有场员超过1秒的次数。

---

## 🧠 总体表现分析

### 🕵️‍♂️ 裁判1

#### 1️⃣ 盲区分析

- **盲区覆盖时间占比**：**0.0031 %**
- **盲区持续时间峰值**：**14 秒**

#### 2️⃣ 位置分布喜好

- **常驻区域范围**：**(11.2, 14.6) - (36.8, 19.8)**
- **密度最大点对**：**(29.09, 20.0)**
- **分布协方差**：**14.44**

---

### 🕵️‍♂️ 裁判2

#### 1️⃣ 盲区分析

- **盲区覆盖时间占比**：**0.0041 %**
- **盲区持续时间峰值**：**8 秒**

#### 2️⃣ 位置分布喜好

- **常驻区域范围**：**(3.2, 6.6) - (29.6, 16.6)**
- **密度最大点对**：**(13.74, 8.28)**
- **分布协方差**：**12.07**

---

### 📊 总体

#### 1️⃣ 双裁判盲区分析

- **盲区交叠时间占比**：**0.19 %**

#### 2️⃣ 站位分析（是否始终处于对角包裹所有场员）

- **对角站位准确率**：**0.16 %**

---

## 🚀 改进建议

### 🏆 裁判1

{{ 裁判1改进建议 }}

---

### 🏆 裁判2

{{ 裁判2改进建议 }}
    """

    # 调用函数获取占位符字典
    report_type = "Referee"  # 报告类型
    placeholder_dict = get_placeholder_suggestions(report_content, report_type)

    # 打印结果
    print(json.dumps(placeholder_dict, indent=4, ensure_ascii=False))
