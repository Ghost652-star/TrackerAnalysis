# 摄像模式分流与单机位自动跟随实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让用户在上传前选择手动标定或单机位自动跟随，并使自动跟随模式以首帧标定为锚点持续更新 28×15 米球场映射。

**Architecture:** 任务保存 `cameraMode`，上传接口验证并传给视频处理器。手动模式维持现有关键帧单应性逻辑；自动模式通过独立 `CameraMotionTracker` 用 LK 光流和 RANSAC 跟踪连续背景运动，产出逐帧单应性映射供裁剪和脚点投影共用。低质量映射明确为空，不进入米制统计。

**Tech Stack:** Vue 3 / TypeScript、FastAPI、SQLAlchemy、OpenCV、Python `unittest.mock`（项目环境未安装 pytest）。

## Global Constraints

- 仅支持同一台相机连续左右移动与轻微变焦；不支持硬切、多机位、回放和特写。
- 合法模式仅为 `manual_keyframes` 和 `follow_pan`；缺失模式兼容为 `manual_keyframes`。
- 所有有效位置坐标必须是 FIBA `28m × 15m` 米制坐标。
- 自动模式初始关键帧仍需至少 8 个可见地标；人工修正关键帧可重新锚定映射。
- 少于 12 个光流匹配、少于 8 个 RANSAC 内点，或连续失效超过 30 帧时，该帧没有有效场地映射。
- 不能把无有效映射的检测框写入 `wrapped_points.txt`、距离、速度或热图统计。
- 不提交视频、模型输出、数据库文件或 `video-inspection/` 临时目录。

---

### Task 1: 任务摄像模式的模型、上传验证与持久化

**Files:**

- Modify: `floorball_backend/models/task.py`
- Modify: `floorball_backend/services/task_manager.py`
- Modify: `floorball_backend/main.py`
- Create: `floorball_backend/tests/test_camera_mode.py`

**Interfaces:**

- Produces `normalize_camera_mode(camera_mode: str | None) -> str`。
- `TaskManager.create_task(..., camera_mode: str = "manual_keyframes")` 保存模式。
- `POST /api/upload` 接受 `camera_mode` form field，并拒绝不合法值。

- [ ] **Step 1: 写出失败测试**

```python
def test_normalize_camera_mode_defaults_to_manual():
    assert normalize_camera_mode(None) == "manual_keyframes"

def test_normalize_camera_mode_rejects_unknown_value():
    with pytest.raises(ValueError, match="camera_mode"):
        normalize_camera_mode("broadcast")

def test_create_task_persists_follow_pan_mode():
    manager, task = make_manager_with_fake_db()
    manager.create_task("task-1", "video.mp4", 10, "[]", camera_mode="follow_pan")
    assert task.cameraMode == "follow_pan"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `..\\venv\\Scripts\\python.exe -c "... test_camera_mode ..."`

Expected: `normalize_camera_mode` 或 `cameraMode` 尚不存在。

- [ ] **Step 3: 实现最小后端接口**

```python
VALID_CAMERA_MODES = {"manual_keyframes", "follow_pan"}

def normalize_camera_mode(camera_mode: str | None) -> str:
    mode = camera_mode or "manual_keyframes"
    if mode not in VALID_CAMERA_MODES:
        raise ValueError(f"unsupported camera_mode: {mode}")
    return mode
```

在 `Task` 新增 `cameraMode = Column(String(32), default="manual_keyframes")`；在启动兼容 SQL 中添加列。上传接口规范化该字段、写入任务并传入 `process_video()`。

- [ ] **Step 4: 运行测试确认通过**

Run: `..\\venv\\Scripts\\python.exe -c "... test_camera_mode ..."`

Expected: 三项断言通过。

- [ ] **Step 5: 提交本任务**

```powershell
git add floorball_backend/models/task.py floorball_backend/services/task_manager.py floorball_backend/main.py floorball_backend/tests/test_camera_mode.py
git commit -m "feat: persist camera processing mode"
```

### Task 2: 实现可验证的连续相机运动估计器

**Files:**

- Create: `floorball_backend/services/camera_motion.py`
- Create: `floorball_backend/tests/test_camera_motion.py`

**Interfaces:**

- Produces `CameraMotionTracker(initial_matrix: np.ndarray, max_lost_frames: int = 30)`。
- `update(previous_frame: np.ndarray, current_frame: np.ndarray) -> np.ndarray | None` 返回当前帧像素→米制矩阵，或 `None`。
- `reset(matrix: np.ndarray) -> None` 用人工修正关键帧重新锚定。

- [ ] **Step 1: 写出失败测试**

```python
def test_tracker_keeps_court_coordinate_stable_after_known_translation():
    tracker = CameraMotionTracker(np.eye(3))
    previous, current = translated_dot_frames(dx=12, dy=-5)
    matrix = tracker.update(previous, current)
    assert np.allclose(project(matrix, (112, 95)), (100, 100), atol=1.0)

def test_tracker_returns_none_after_too_many_untrackable_frames():
    tracker = CameraMotionTracker(np.eye(3), max_lost_frames=2)
    blank = np.zeros((200, 300, 3), dtype=np.uint8)
    assert tracker.update(blank, blank) is None
    assert tracker.update(blank, blank) is None
    assert tracker.update(blank, blank) is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `..\\venv\\Scripts\\python.exe -c "... test_camera_motion ..."`

Expected: `CameraMotionTracker` 不存在。

- [ ] **Step 3: 实现最小估计器**

使用 `cv2.goodFeaturesToTrack`、`cv2.calcOpticalFlowPyrLK` 和 `cv2.findHomography(previous, current, cv2.RANSAC, 2.0)`；只接受至少 12 个有效匹配和 8 个内点。若上一帧到当前帧变换为 `A`，更新 `H_current = H_previous @ inverse(A)`。失效时递增计数，超过阈值或首帧无法估计返回 `None`。

- [ ] **Step 4: 运行测试确认通过**

Run: `..\\venv\\Scripts\\python.exe -c "... test_camera_motion ..."`

Expected: 已知平移下球场坐标稳定；空画面最终返回 `None`。

- [ ] **Step 5: 提交本任务**

```powershell
git add floorball_backend/services/camera_motion.py floorball_backend/tests/test_camera_motion.py
git commit -m "feat: track continuous camera motion"
```

### Task 3: 将自动逐帧映射接入裁剪和轨迹处理

**Files:**

- Modify: `floorball_backend/services/video_processor.py`
- Modify: `floorball_backend/services/homography.py`
- Modify: `floorball_backend/tests/test_camera_motion.py`

**Interfaces:**

- Consumes `camera_mode: str` 和 `CameraMotionTracker`。
- Produces `ProcessVideoTools.frame_matrices: dict[int, np.ndarray | None]`。
- `matrix_for_frame(frame_id: int) -> np.ndarray | None` 为裁剪与脚点映射提供唯一矩阵来源。

- [ ] **Step 1: 写出失败测试**

```python
def test_follow_pan_uses_repair_keyframe_as_new_anchor():
    matrices = build_follow_pan_matrices(frames, keyframes=[initial, repair])
    assert np.allclose(matrices[repair.frame], get_matrix([repair], repair.frame))

def test_invalid_follow_pan_frame_is_excluded_from_metric_tracks():
    assert map_footpoint(None, 120, 80) is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `..\\venv\\Scripts\\python.exe -c "... test_camera_motion integration ..."`

Expected: 映射构建器与空映射过滤尚不存在。

- [ ] **Step 3: 实现最小处理链分流**

- 在 `ProcessVideoTools` 保存 `camera_mode`；
- 手动模式继续调用当前关键帧插值 `get_matrix()`；
- 自动模式在加边框后的连续帧上构建 `frame_matrices`；关键帧时间到达时调用 `tracker.reset(get_matrix([keyframe], frame))`；
- `crop_polygon()` 仅在矩阵有效时使用该矩阵反投影球场，失效帧输出原始帧而非错误灰色场地；
- `read_txt_by_line()` 仅在矩阵有效且脚点在场内时写出米制坐标。

- [ ] **Step 4: 运行测试确认通过**

Run: `..\\venv\\Scripts\\python.exe -c "... test_camera_motion integration ..."`

Expected: 修正帧重置矩阵；无矩阵帧不进入输出轨迹。

- [ ] **Step 5: 提交本任务**

```powershell
git add floorball_backend/services/video_processor.py floorball_backend/services/homography.py floorball_backend/tests/test_camera_motion.py
git commit -m "feat: apply follow-pan mapping to video processing"
```

### Task 4: 增加上传模式选择和自动模式标定提示

**Files:**

- Modify: `floorball_frontend/src/views/floorball/parsevideo/Step1.vue`
- Modify: `floorball_frontend/src/components/Upload/src/BasicUpload.vue`
- Modify: `floorball_frontend/src/components/Upload/src/components/UploadModal.vue`
- Modify: `floorball_frontend/src/components/frameselector/FrameSelector.vue`
- Modify: `floorball_frontend/src/views/floorball/parsevideo/Step2.vue`

**Interfaces:**

- `Step1` holds `cameraMode: 'manual_keyframes' | 'follow_pan'`.
- `BasicUpload` accepts prop `cameraMode` and forwards it to `UploadModal`.
- `UploadModal` adds `camera_mode` to `FormData`.
- `FrameSelector` accepts prop `cameraMode` and alters only instructions/controls, not coordinate payload shape.

- [ ] **Step 1: 写出失败的前端行为检查**

在现有前端没有测试运行器的前提下，编写可独立调用的模式常量/规范化函数，并断言：

```ts
expect(normalizeCameraMode(undefined)).toBe('manual_keyframes');
expect(cameraModeCopy('follow_pan')).toContain('自动跟随');
```

- [ ] **Step 2: 运行检查确认失败**

Run: `pnpm exec eslint src/views/floorball/parsevideo/Step1.vue`

Expected: 新的模式辅助函数/绑定尚不存在。

- [ ] **Step 3: 实现前端交互**

- 在文件上传按钮前渲染两个单选项；上传后锁定本次选择；
- 默认手动模式；
- 自动模式将模式透传至 multipart 上传请求；
- 标定页显示“初始标定”和“保存修正关键帧”文案，并保持至少 8 个可见地标与场外屏蔽区；
- 进度页在后端状态为 `camera_motion` 时显示“正在追踪相机移动”。

- [ ] **Step 4: 运行定向检查确认通过**

Run: `pnpm exec eslint src/views/floorball/parsevideo/Step1.vue src/components/Upload/src/BasicUpload.vue src/components/Upload/src/components/UploadModal.vue src/components/frameselector/FrameSelector.vue src/views/floorball/parsevideo/Step2.vue`

Expected: 无 ESLint 错误。

- [ ] **Step 5: 提交本任务**

```powershell
git add floorball_frontend/src/views/floorball/parsevideo/Step1.vue floorball_frontend/src/components/Upload/src/BasicUpload.vue floorball_frontend/src/components/Upload/src/components/UploadModal.vue floorball_frontend/src/components/frameselector/FrameSelector.vue floorball_frontend/src/views/floorball/parsevideo/Step2.vue
git commit -m "feat: select camera processing mode before upload"
```

### Task 5: 集成验证与发布

**Files:**

- Modify: only files above if verification finds a defect.

- [ ] **Step 1: 运行全部后端回归检查**

Run: `..\\venv\\Scripts\\python.exe -c "... all tests in floorball_backend/tests ..."`

Expected: 现有单应性、任务状态、摄像模式和相机运动检查全部通过。

- [ ] **Step 2: 运行 Python 静态编译与前端定向检查**

Run:

```powershell
..\\venv\\Scripts\\python.exe -m py_compile services\\camera_motion.py services\\video_processor.py services\\task_manager.py main.py
pnpm exec eslint src/views/floorball/parsevideo/Step1.vue src/components/Upload/src/BasicUpload.vue src/components/Upload/src/components/UploadModal.vue src/components/frameselector/FrameSelector.vue src/views/floorball/parsevideo/Step2.vue
git diff --check
```

Expected: 命令全部成功；若全量 `pnpm type:check` 仍报既有项目错误，应记录但不将其归因于本功能。

- [ ] **Step 3: 手动验收**

1. 上传前选择手动模式，确认现有标定界面和任务可用；
2. 上传前选择自动跟随模式，确认首帧标定、修正关键帧说明和“追踪相机移动”状态出现；
3. 用左右平移的录像验证脚点仍投到同一球场位置；
4. 在模糊或无纹理段确认空间轨迹不继续写入错误坐标。

- [ ] **Step 4: 最终提交并推送**

```powershell
git add <verified feature files>
git commit -m "feat: support follow-pan camera analysis"
git push origin main
```

## Plan self-review

- [x] 覆盖上传选择、任务持久化、两条后端分流、自动相机运动、前端标定提示、质量失效和发布。
- [x] 手动模式的兼容默认值、有效映射条件、米制坐标与不提交临时大文件均已明确。
- [x] 后续任务所用的模式名、函数名和数据结构在前序任务中定义。
- [x] 计划没有未定项、占位实现或含糊的“适当处理”要求。
