# 可见地标球场映射与任务完成状态实施计划

> **For implementation:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task by task.

**Goal:** 让角落机位只标注画面内可见的 8–12 个篮球场地标，系统自动推算完整球场范围；同时修复 GPU 跟踪结束后任务卡在 20% 的状态问题。

**Architecture:** 前端提交带真实 FIBA 坐标的可见地标，而非强制四个外角。后端以这些对应点计算“视频像素 → 28 × 15 米球场”的单应矩阵，并用其逆矩阵把标准球场矩形投回当前视频帧，得到自动裁剪范围。追踪结果只保留映射到球场范围内且不位于人工屏蔽区的脚点。任务处理改为可见的阶段状态，并保证成功与失败都写回数据库。

**Tech Stack:** Vue 3 / TypeScript、FastAPI / Python、OpenCV、MySQL、现有 FairMOT 处理链。

**Global constraints**

- 新界面不要求、也不展示完整球场四角；最少选择 8 个可见地标。
- 后端继续接受历史四点标定 JSON，避免旧任务和旧保存数据失效。
- 球场坐标的唯一真值为 FIBA `28m × 15m`；不要将像素坐标标为米。
- 场外屏蔽区仍在原视频像素坐标判断，并与球场范围过滤同时生效。
- 不提交视频、模型输出、数据库文件、缓存或 `video-inspection/` 临时目录。

## Task 1: 为自由可见地标建立后端单元测试

**Files:**

- Create: `floorball_backend/tests/test_homography.py`
- Modify: `floorball_backend/services/homography.py`

**Step 1: Write the failing tests**

覆盖以下纯函数行为：

```python
def test_new_calibration_accepts_eight_non_corner_landmarks():
    # 仅提供中线、罚球区、圆心等 8 个带 court_x/court_y 的点
    # parse_calibration 应成功，且不要求 top_left/top_right 等四角 id

def test_legacy_four_corner_calibration_is_still_supported():
    # 历史四个二维点仍会被映射为标准球场四角

def test_projected_court_polygon_round_trips_to_video_space():
    # 已知仿射/透视矩阵下，28×15 矩形反投影后应有四个有限像素点
```

**Step 2: Run the test to verify it fails**

Run: `..\venv\Scripts\python.exe -m pytest floorball_backend\tests\test_homography.py -q`

Expected: 新格式测试因强制四个角点而失败，或因新辅助函数不存在而失败。

**Step 3: Implement the smallest change**

- 在 `homography.py` 中取消新格式对 `CORNER_IDS` 的强制校验；保留最少四个不共线点的底层保护。
- 保留“恰好四个旧点且无真实坐标”时的历史角点映射。
- 新增 `court_polygon_in_source(...)`：获取当前帧单应矩阵，求逆后把 `[(0,0), (28,0), (28,15), (0,15)]` 投影回原视频像素空间。
- 让质量评估继续对用户实际选择的点计算 RANSAC 内点与以米为单位的重投影误差。

**Step 4: Run the tests to verify they pass**

Run: `..\venv\Scripts\python.exe -m pytest floorball_backend\tests\test_homography.py -q`

Expected: 全部通过。

## Task 2: 用自动球场范围替代四角裁剪，并过滤场外轨迹

**Files:**

- Modify: `floorball_backend/services/video_processor.py`
- Modify: `floorball_backend/services/homography.py`
- Modify: `floorball_backend/tests/test_homography.py`

**Step 1: Write the failing tests**

为“投影后的场地矩形”增加断言，并为坐标边界判断提取/测试一个无副作用的小辅助函数：

```python
def test_standard_court_boundary_includes_edges_and_rejects_outside():
    assert is_point_on_court(0, 0)
    assert is_point_on_court(28, 15)
    assert not is_point_on_court(28.01, 7.5)
```

**Step 2: Run the test to verify it fails**

Run: `..\venv\Scripts\python.exe -m pytest floorball_backend\tests\test_homography.py -q`

Expected: 边界辅助函数未定义或现有处理链无法满足断言。

**Step 3: Implement the smallest change**

- `crop_polygon()` 每帧调用 `court_polygon_in_source()`，将标准球场矩形自动反投影出的多边形作为 mask，而不是从用户点中取四个“角”。
- 允许反投影角落位于视频画面外；OpenCV mask 自然只裁剪可见部分。
- 在追踪文本转换为球场坐标后，保留 `0 ≤ x ≤ 28`、`0 ≤ y ≤ 15` 的脚点；人工屏蔽区判断仍先基于原视频脚点执行。
- 清理只为旧四角裁剪服务的调用；保留旧数据解析接口，避免破坏已保存的标定。

**Step 4: Run focused verification**

Run: `..\venv\Scripts\python.exe -m pytest floorball_backend\tests\test_homography.py -q`

Expected: 全部通过。

## Task 3: 简化前端标定操作和文案

**Files:**

- Modify: `floorball_frontend/src/components/frameselector/FrameSelector.vue`
- Modify: `floorball_frontend/src/views/floorball/parsevideo/Step1.vue`（仅在现有校验或提示由此处控制时）

**Step 1: Add an executable UI check**

若该 workspace 已有前端测试框架，则为“8 点可保存、不要求四角”添加组件测试；若没有，则把该行为写入 `FrameSelector.vue` 的类型化校验，并用 TypeScript 编译作为可执行检查。

**Step 2: Verify the old behavior**

Run: `pnpm type:check`

Expected before implementation: 编译可通过，但 UI 仍显示四角必选和四角虚线框，作为人工回归基线。

**Step 3: Implement the smallest change**

- 删除四个角点的禁用/必选逻辑，不再要求用户把不可见角点拖进画面。
- 保存条件改为“至少 8 个启用的、坐标有效的地标”。
- 移除由四个角点生成的虚线四边形和“必须保留四角”的提示。
- 将操作说明改成：只勾选并拖动画面内清晰可见的点；选择 8–12 个；系统会自动推算完整场地范围。
- 保持当前横向布局、关键帧保存、质量检查、屏蔽区绘制和 `update:exclusion-zones` 事件不变。

**Step 4: Verify frontend correctness**

Run: `pnpm type:check`

Expected: 通过，且不产生 TypeScript/Vue 模板错误。

## Task 4: 修复处理阶段与完成/失败状态写回

**Files:**

- Modify: `floorball_backend/services/video_processor.py`
- Modify: `floorball_backend/services/task_manager.py`
- Modify: `floorball_frontend/src/views/floorball/parsevideo/Step2.vue`
- Create: `floorball_backend/tests/test_task_manager.py`

**Step 1: Write the failing tests**

```python
def test_complete_task_sets_completed_and_100_percent():
    # 内存任务与持久化任务均应为 completed / 100

def test_fail_task_persists_an_error_status():
    # 后处理异常不会无限停在 processing
```

**Step 2: Run the test to verify it fails**

Run: `..\venv\Scripts\python.exe -m pytest floorball_backend\tests\test_task_manager.py -q`

Expected: `complete_task()` 未写入 100%，或错误状态未持久化。

**Step 3: Implement the smallest change**

- 处理链显式报告 `preprocessing`、`tracking`、`postprocessing`、`completed`；跟踪阶段按可获得的帧进度更新，而不始终为 0。
- GPU 推理返回后立即切换为 `postprocessing`，再执行大文件读取、轨迹/报告整理。
- `complete_task()` 在内存和 MySQL 中写入 `completed`、`progress=100`、最终帧数与结果路径。
- 在异步处理入口包裹异常：记录错误，调用失败状态写回，并让状态接口返回可读错误信息。
- `Step2.vue` 识别 `postprocessing`，显示“正在整理轨迹”；对 `failed` 显示错误并停止轮询。保持现有阶段权重，但不要再把 `processing:0` 伪装成可无限等待的 20%。

**Step 4: Run focused verification**

Run: `..\venv\Scripts\python.exe -m pytest floorball_backend\tests\test_task_manager.py -q`

Expected: 全部通过。

## Task 5: 集成验证、人工回归与提交

**Files:**

- Modify as needed only for test/build failures in the files above.

**Step 1: Run all added backend tests**

Run: `..\venv\Scripts\python.exe -m pytest floorball_backend\tests -q`

Expected: 所有新增测试通过。

**Step 2: Run frontend static verification**

Run: `pnpm type:check`

Expected: 通过。

**Step 3: Review change scope**

Run: `git diff --check` and `git status --short`

Expected: 无空白错误；只包含上述源码、测试、计划文档和必要的锁文件变更。

**Step 4: Manual browser regression**

使用角落机位视频验证：

1. 打开标定页，取消不可见的外角点，仅启用 8 个可见点。
2. 保存关键帧并查看质量提示；确认没有手工四角虚线框。
3. 启动任务；确认阶段依次显示预处理、GPU 跟踪、轨迹整理、完成，最终为 100%。
4. 在替补席划屏蔽区；确认屏蔽区内的人不进入最终轨迹。

**Step 5: Commit and push only after verification**

提交功能改动到 `main`，推送 `origin main`；不提交 `video-inspection/` 或生成的视频/结果文件。

## Plan review checklist

- [x] 直接覆盖已确认的可见地标方案：8–12 点、无四角强制、自动反投影范围。
- [x] 保留历史四点数据兼容性，且明确唯一米制坐标标准。
- [x] 覆盖任务卡在 20% 的根因：GPU 后处理没有完成/失败状态写回。
- [x] 每一项都列出具体文件、先失败测试、实现、验证命令与预期结果。
- [x] 明确排除临时检查目录和大文件，避免误提交。
