# 更新报告

**分支**: `feat/multi-ai-provider-300726`
**基准**: `main`
**日期**: 2026-07-30

---

## 概述

本次更新围绕三个主题：**多 AI 服务商支持**、**GPU 加速与性能优化**、**Bug 修复与体验改进**。涉及 51 个文件，新增约 1961 行，删除约 931 行。

---

## 1. 多 AI 服务商支持

### 后端
- **config.py**: 重构为多 Provider 配置结构。内置 DeepSeek，支持运行时添加任意 OpenAI 兼容服务商（自定义 `base_url` / `api_key` / `model`），提供 `get_providers()` / `get_active_provider()` / `update_providers()` / `remove_provider()` 等接口
- **main.py**: 新增四个 API 端点
  - `GET /api/settings/ai-providers` — 获取所有 provider 配置
  - `PUT /api/settings/ai-providers` — 保存配置并切换激活
  - `DELETE /api/settings/ai-providers/{name}` — 删除自定义 provider
  - `POST /api/settings/ai-providers/test` — 测试连接
- **api_using.py**: 从硬编码 DeepSeek 改为动态读取 `settings.get_active_provider()`，支持任意 provider 生成报告

### 前端
- **settings.ts**: 新增 `getAiProvidersApi()` / `updateAiProvidersApi()` / `deleteAiProviderApi()` / `testAiProviderApi()`
- **settings/index.vue**: 全新 Provider 管理页面，支持 Tab 切换、编辑、测试连接、删除、保存、重置
- **路由**: 新增 `/settings` → `SystemSettings` 路由模块

---

## 2. GPU 加速与性能优化

- **det_infer.py**: 增加 CUDA / GPU 设备检测与自动切换，CPU 回退机制
- **parse_data.py**: 优化数组越界判断，增加空数据安全处理
- **video_processor.py**: 重写帧处理逻辑，错误容灾，帧定位优化
- **task_manager.py**: 任务状态流转优化
- **role_cluster.py**: 重构聚类逻辑，增加空值防御
- 各 service 层代码精简与异常处理加固

---

## 3. Bug 修复与体验改进

### 修复
- **step3 提交卡死**: Step3 完成标注后未 `await complete_annotation`，导致界面卡死
- **坐标 keyframes 解析**: 修复嵌套 keyframes 格式导致的解析失败
- **守门员提取**: `extract_goalkeepers` 中坐标解析兼容性修复
- **模型路径错误**: 修正推理时模型文件路径
- **侧边栏手风琴模式**: `accordion: true` 导致无法同时展开多个菜单，强制设为 false 并在 `initAppConfig.ts` 中覆盖缓存
- **历史赛事时间排序**: 后端增加 `ORDER BY taskTime DESC`，前端改用 `Date` 比较函数并设置默认降序

### 体验改进
- **FrameSelector 重写**: 大幅重构帧选择器组件
- **UploadModal 优化**: 上传流程完善
- **PlayerTable/ChooseAndMatch 等页面**: 空数据提示与加载状态处理
- **配置页面美化**: 每个字段带图标和描述说明

---

## 关键文件清单

| 文件 | 改动类型 |
|------|----------|
| `floorball_backend/config.py` | 重构 — 多 Provider 配置 |
| `floorball_backend/main.py` | 重构 — 新增 Provider API |
| `floorball_backend/mot_model/api_using.py` | 修改 — 动态 Provider |
| `floorball_backend/crud/task_crud.py` | 修改 — 时间排序 |
| `floorball_frontend/src/views/floorball/settings/index.vue` | **新增** — Provider 管理页 |
| `floorball_frontend/src/api/floorball/settings.ts` | **新增** — API 层 |
| `floorball_frontend/src/router/routes/modules/settings.ts` | **新增** — 路由 |
| `floorball_frontend/src/settings/projectSetting.ts` | 修改 — 关掉手风琴 |
| `floorball_frontend/src/logics/initAppConfig.ts` | 修改 — 覆盖缓存 |
| `floorball_frontend/src/views/floorball/dataset/taskTable.vue` | 修改 — 时间排序 |
