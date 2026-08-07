# 篮球战术知识库

本目录存放篮球战术参考文档，用于增强视频分析报告的战术深度。

## 文件结构

| 文件 | 内容 |
|------|------|
| `01_挡拆攻防.md` | 挡拆进攻阅读、防守覆盖策略（Drop/Switch/Blitz/ICE） |
| `02_区域联防与破解.md` | 2-3联防、3-2联防原理与破解方法 |
| `03_人盯人防守.md` | 人盯人防守体系、协防轮转、训练方法 |
| `04_快攻与过渡进攻.md` | 快攻发动、推进路线、转换进攻决策 |
| `05_比赛管理与战术调整.md` | 节奏控制、错位利用、关键时刻策略 |

## 使用方式

### 当前（方案 B：关键词匹配）

`services/knowledge_retriever.py` 会读取本目录下的 Markdown 文件，根据报告类型
和视频分析数据中的关键词检索相关段落，注入到 DeepSeek 的 prompt 中。

### 未来（方案 A：向量检索）

预留了 `KnowledgeRetriever` 接口，可替换为 ChromaDB + 任意 embedding 模型
（本地 bge/m3e 或 OpenAI/Cohere API）。只需实现 `embed()` 和 `search()` 方法，
无需改动报告生成流程。

## 扩充知识库

1. 将新的战术文档（Markdown/PDF/TXT）放入本目录
2. 如果是 PDF，先用解析脚本转为文本
3. 重启后端，`knowledge_retriever.py` 会自动加载新文件
