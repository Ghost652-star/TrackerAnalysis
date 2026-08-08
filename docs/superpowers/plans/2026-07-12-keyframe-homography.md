# Keyframe Homography Phase 1 — Implementation Plan

> **For agentic workers:** Implement task-by-task. Steps use checkbox syntax.

**Goal:** Allow users to mark court corners on as many timeline keyframes as they want; project tracks with per-frame interpolated homography so path/heatmap/speed charts work on panning footage.

**Architecture:** Backend parses `coordinates` as either legacy 4-point list or `{keyframes:[{frame,points}]}`. `get_matrix(frame_id)` interpolates corner points between keyframes then calls `cv2.getPerspectiveTransform`. Frontend FrameSelector gains video seek + keyframe list; upload sends keyframes JSON. `parse_data` speed uses meter coords.

**Tech Stack:** FastAPI, OpenCV, Vue 3, existing FairMOT pipeline.

**Global Constraints:**
- User chooses keyframe count (minimum 1)
- Never average homography matrices element-wise
- Legacy 4-point upload must keep working
- Same analytics outputs as today (path, heatmap, speed/accel, reports)
- Repo has no test suite — verify with a small runnable script + manual UI check

## File map

| File | Responsibility |
|------|----------------|
| `floorball_backend/services/homography.py` | Parse coords, interpolate points, `get_matrix` |
| `floorball_backend/services/video_processor.py` | Use per-frame H when writing `wrapped_points.txt`; nearest-keyframe crop polygon |
| `floorball_backend/mot_model/parse_data.py` | Speed/accel from `x_real`/`y_real` |
| `floorball_backend/scripts/verify_homography.py` | Manual verification of parse + interpolate |
| `floorball_frontend/src/components/frameselector/FrameSelector.vue` | Video timeline + save/delete keyframes |
| `floorball_frontend/src/components/Upload/src/components/UploadModal.vue` | Pass video file URL; submit keyframes JSON |

---

### Task 1: Backend homography helpers

**Files:**
- Create: `floorball_backend/services/homography.py`
- Create: `floorball_backend/scripts/verify_homography.py`

**Produces:**
- `parse_calibration(coordinates: str) -> list[dict]` with `{frame: int, points: list[tuple[float,float]]}` sorted by frame
- `matrix_from_points(points, dst_w, dst_h) -> np.ndarray` (same point-swap convention as current `process_video`)
- `get_matrix(keyframes, frame_id, dst_w, dst_h) -> np.ndarray`
- `nearest_keyframe_points(keyframes, frame_id) -> list[tuple]`

- [ ] Implement `homography.py` as specified in design doc §3–4
- [ ] Add `verify_homography.py` that prints matrices for frame 0 / mid / last with 2 keyframes
- [ ] Run: `python scripts/verify_homography.py` from `floorball_backend` (or with PYTHONPATH)

---

### Task 2: Wire video_processor to per-frame H

**Files:**
- Modify: `floorball_backend/services/video_processor.py`

**Consumes:** `parse_calibration`, `get_matrix`, `nearest_keyframe_points`

- [ ] In `__init__`, parse keyframes via `parse_calibration`; keep `self.points` as first keyframe for legacy helpers
- [ ] Replace single `process_video()` global matrix with building nothing persistent OR store keyframes only
- [ ] `crop_polygon`: use `nearest_keyframe_points` for mask (spec MVP)
- [ ] `read_txt_by_line`: for each MOT line, `frame_id = int(split_line[0])`, apply `get_matrix(..., frame_id)`, write wrapped point
- [ ] Ensure 1-keyframe path matches old behavior

---

### Task 3: Fix speed/accel units in parse_data

**Files:**
- Modify: `floorball_backend/mot_model/parse_data.py` (`draw_speed_acceleration`)

- [ ] Use `x_real`/`y_real` (fallback to `x`/`y` if missing) for diffs
- [ ] Keep return shape the same for report context

---

### Task 4: Frontend keyframe FrameSelector

**Files:**
- Modify: `floorball_frontend/src/components/frameselector/FrameSelector.vue`
- Modify: `floorball_frontend/src/components/Upload/src/components/UploadModal.vue`

- [ ] Accept optional `videoFile` / `videoUrl`; render `<video>` seekable + 4 drag points overlay
- [ ] UI: timeline range input, “保存当前关键帧”, list of saved frames with delete
- [ ] Emit `update:calibration` as `{ keyframes: [{ frame, points }] }` in pixel coords (same formula as `getActualCoordinates`)
- [ ] Emit at least frame 0 on first save or auto-save on stopDrag when no keyframes yet
- [ ] UploadModal: create object URL from selected video; pass to selector; `coordinates = JSON.stringify(calibration)`
- [ ] Disable start upload if zero keyframes; hint text about marking again when camera moves

---

### Task 5: Smoke check

- [ ] Legacy: mentally / with sample — 4-point array still parses
- [ ] New: 2+ keyframes JSON parses; verify script OK
- [ ] Frontend builds / typecheck if feasible (`pnpm` in floorball_frontend)

---

## Spec coverage

| Spec item | Task |
|-----------|------|
| User-chosen keyframe count | Task 4 |
| Corner interpolation not matrix avg | Task 1 |
| Legacy 4-point compat | Task 1–2 |
| Per-frame project to wrapped_points | Task 2 |
| Nearest-keyframe crop MVP | Task 2 |
| Same analytics outputs | Task 2–3 |
| Speed meter units | Task 3 |
