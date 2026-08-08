# 更新报告

**分支**: `publish/rag-aliyun-070826`
**基准**: `main`
**日期**: 2026-08-07

---

## 概述

本次更新在**多 AI 服务商支持**的基础上，合并了**篮球 RAG 多模态报告管线**（视觉理解 + 向量检索 + LLM 报告生成），新增**阿里云 DashScope 独立配置**（支持在前端设置并持久化到 `.env`），并修复了 GPU 推理环境、报告生成降级路径与上传交互问题。相对 `main` 共 13 个提交。

---

## 1. 多 AI 服务商支持

### 后端
- **config.py**: 多 Provider 配置结构。内置 DeepSeek，支持运行时添加任意 OpenAI 兼容服务商（`base_url` / `api_key` / `model`），提供 `get_providers()` / `get_active_provider()` / `update_providers()` / `remove_provider()`
- **main.py**: `GET/PUT /api/settings/ai-providers`、`DELETE /api/settings/ai-providers/{name}`、`POST /api/settings/ai-providers/test`
- **api_using.py**: 报告生成动态读取 `settings.get_active_provider()`，不再硬编码

### 前端
- **settings.ts** / **settings/index.vue**: Provider 管理页（Tab 切换、编辑、测试连接、删除、保存、重置）
- **路由**: `/settings` → `SystemSettings`

---

## 2. 篮球 RAG 多模态报告管线（阿里云）

### 知识库与检索
- **knowledge_base/**: 5 篇篮球战术知识文档（挡拆攻防、区域联防、人盯人、快攻过渡、比赛管理与战术调整）+ README
- **knowledge_retriever.py**: DashScope `text-embedding-v3` 向量化知识库 + 余弦相似度 top-k 检索，`qwen-plus` 生成检索词；**阿里云不可用时自动降级为关键词匹配**
- **vision_analyzer.py**: `qwen-vl-plus` 解读报告中热力图/轨迹图/阵型图，转为文字描述

### 3 阶段报告生成
- **api_using.py**: 重写为 3 阶段管线（视觉理解 → 知识库检索 → 报告生成），最终生成用 `glm-5.2`（含 `reasoning_content` 思考模式处理）；**无阿里云 key 时跳过视觉阶段并回退当前激活 provider**，保证不回归原 DeepSeek 流程

### 阿里云独立配置（可持久化）
- **config.py**: `ALIYUN_*` 全部改为 `@property` 实时读 `os.environ`；`load_dotenv` 读取项目根 `.env`；提供 `get_aliyun_config()`（脱敏）/ `save_aliyun_config()`（写 `os.environ` + 持久化 `.env`，立即生效无需重启）
- **main.py**: `GET/PUT /api/settings/aliyun`、`POST /api/settings/aliyun/test`（测试连接）
- **前端设置页重构**: 阿里云 RAG 配置区**置顶**（可编辑 api_key / base_url / 4 个模型名 + 测试连接），AI Provider 区**置底**并标注为"降级服务商"（未配置阿里云 key 时使用）
- **移除硬编码密钥**: DeepSeek key 从代码中移除，只保留在 gitignored 的 `.env` 中

---

## 3. GPU 加速与性能优化

- **det_infer.py**: CUDA / GPU 设备检测与自动切换，CPU 回退机制
- **parse_data.py**: 数组越界判断、空数据安全处理
- **video_processor.py**: 帧处理逻辑重写、错误容灾、帧定位优化
- **start_backend.bat（新增）**: 封装 GPU 启动环境（venv 解释器 + cuDNN/cuBLAS DLL 路径），修复因解释器/PATH 配置漂移导致推理回退 CPU 的问题

---

## 4. Bug 修复与体验改进

### 修复
- **报告生成卡住**: 修正无 key 时 `_retrieve_dashscope` 返回类型错误导致的报告生成失败；Team 报告异常不再中断整体流程
- **上传文件名作为比赛名**: 上传视频时自动用文件名（去扩展名）作为 `contestName`，历史赛事页可直接识别
- **step3 提交卡死**: Step3 完成标注后补 `await complete_annotation`
- **坐标 keyframes 解析**: 嵌套格式解析修复
- **历史赛事时间排序**: 后端 `ORDER BY taskTime DESC`，前端默认降序

### 体验改进
- **设置页**: 每个字段带图标和描述，分区明确（阿里云 RAG 优先、AI Provider 降级）
- **上传流程**: 比赛名自动填充

---

## 关键文件清单

| 文件 | 改动类型 |
|------|----------|
| `floorball_backend/config.py` | 重构 — 多 Provider + ALIYUN property + .env 持久化 |
| `floorball_backend/main.py` | 重构 — Provider/Aliyun API + 文件名作比赛名 |
| `floorball_backend/mot_model/api_using.py` | 重写 — 3 阶段 RAG 报告管线 + 降级 |
| `floorball_backend/services/knowledge_retriever.py` | **新增** — 向量检索 + 关键词降级 |
| `floorball_backend/services/vision_analyzer.py` | **新增** — 视觉理解 |
| `floorball_backend/knowledge_base/` | **新增** — 5 篇篮球战术知识库 |
| `floorball_backend/services/task_manager.py` | 修改 — 支持 contest_name |
| `floorball_backend/start_backend.bat` | **新增** — GPU 启动脚本 |
| `floorball_frontend/src/views/floorball/settings/index.vue` | 重构 — 阿里云 RAG 置顶 + AI Provider 降级说明 |
| `floorball_frontend/src/api/floorball/settings.ts` | 修改 — 新增 Aliyun 相关 API |
