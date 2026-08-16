"""多点、多关键帧的篮球场单应性标定。"""
from __future__ import annotations
import json
from typing import Any, Dict, List, Sequence, Union
import cv2
import numpy as np

Keyframe = Dict[str, Any]
CORNER_IDS = ("top_left", "top_right", "bottom_right", "bottom_left")
COURT_WIDTH_M = 28.0
COURT_HEIGHT_M = 15.0


def calibration_quality(keyframes: Sequence[Keyframe]) -> dict:
    """评估多点标定质量；误差单位为米，供上传页面在处理前提示用户。"""
    if not keyframes:
        raise ValueError("没有可评估的关键帧")
    reports = []
    for keyframe in keyframes:
        points = keyframe["points"]
        if len(points) < 5:
            reports.append({"frame": keyframe["frame"], "point_count": len(points), "inlier_count": 4, "mean_error_m": None, "max_error_m": None, "grade": "basic"})
            continue
        source = np.asarray([[point["x"], point["y"]] for point in points], dtype=np.float32).reshape(-1, 1, 2)
        destination = np.asarray([[point["court_x"] * COURT_WIDTH_M, point["court_y"] * COURT_HEIGHT_M] for point in points], dtype=np.float32).reshape(-1, 1, 2)
        matrix, mask = cv2.findHomography(source, destination, cv2.RANSAC, 0.15)
        if matrix is None or mask is None:
            raise ValueError("无法估计场地标定，请检查点位是否落在对应球场地标上")
        projected = cv2.perspectiveTransform(source, matrix)
        errors = np.linalg.norm(projected.reshape(-1, 2) - destination.reshape(-1, 2), axis=1)
        inliers = mask.reshape(-1).astype(bool)
        inlier_errors = errors[inliers]
        mean_error = float(inlier_errors.mean()) if inlier_errors.size else float(errors.mean())
        max_error = float(inlier_errors.max()) if inlier_errors.size else float(errors.max())
        grade = "good" if mean_error <= 0.15 and int(inliers.sum()) >= 8 else "warning"
        reports.append({"frame": keyframe["frame"], "point_count": len(points), "inlier_count": int(inliers.sum()), "mean_error_m": round(mean_error, 3), "max_error_m": round(max_error, 3), "grade": grade})
    worst = max(reports, key=lambda report: report["mean_error_m"] if report["mean_error_m"] is not None else 999)
    return {"keyframes": reports, "grade": worst["grade"], "message": "标定质量良好" if worst["grade"] == "good" else "建议检查偏离场地线的点位，至少使用 8 个可见地标。"}

def _normalize_points(points: Sequence[Any]) -> list[dict]:
    """标准化标点；旧四角数据仍可使用，新数据要求每点含球场归一化坐标。"""
    if len(points) < 4:
        raise ValueError("每个关键帧至少需要 4 个场地对应点")
    result = []
    for index, point in enumerate(points):
        if not isinstance(point, dict) or "x" not in point or "y" not in point:
            raise ValueError("标定点必须是包含 x、y 的对象")
        item = {"x": float(point["x"]), "y": float(point["y"])}
        if "court_x" not in point or "court_y" not in point:
            if len(points) != 4:
                raise ValueError("多点标定的每个点都必须包含 court_x 和 court_y")
            cx, cy = ((0, 0), (1, 0), (1, 1), (0, 1))[index]
            item.update({"id": CORNER_IDS[index], "court_x": cx, "court_y": cy})
        else:
            item.update({"id": str(point.get("id", f"point_{index}")), "court_x": float(point["court_x"]), "court_y": float(point["court_y"])})
        result.append(item)
    ids = [point["id"] for point in result]
    if len(set(ids)) != len(ids):
        raise ValueError("每个关键帧的场地地标 ID 必须唯一")
    return result

def parse_calibration(coordinates: str) -> List[Keyframe]:
    if not coordinates or not str(coordinates).strip(): raise ValueError("coordinates is empty")
    data = json.loads(coordinates)
    raw = data.get("keyframes") if isinstance(data, dict) else [{"frame": 0, "points": data}]
    if not isinstance(raw, list) or not raw: raise ValueError("keyframes must be a non-empty list")
    keyframes, seen, expected_ids = [], set(), None
    for item in raw:
        frame = int(item.get("frame", 0))
        if frame in seen: raise ValueError(f"duplicate keyframe frame={frame}")
        seen.add(frame); points = _normalize_points(item["points"]); ids = [point["id"] for point in points]
        if expected_ids is None: expected_ids = ids
        elif ids != expected_ids: raise ValueError("所有关键帧必须使用相同点位及顺序")
        keyframe = {"frame": frame, "points": points}
        if item.get("time") is not None: keyframe["time"] = float(item["time"])
        keyframes.append(keyframe)
    return sorted(keyframes, key=lambda keyframe: keyframe["frame"])

def court_axis_bounds(coordinates: Union[str, dict, list]):
    data = json.loads(coordinates) if isinstance(coordinates, str) else coordinates
    frames = data.get("keyframes", []) if isinstance(data, dict) else [{"points": data}]
    points = [point for frame in frames for point in frame.get("points", [])]
    if len(points) < 4: raise ValueError("calibration needs at least 4 points")
    return max(float(p["x"]) for p in points), min(float(p["x"]) for p in points), max(float(p["y"]) for p in points), min(float(p["y"]) for p in points)

def _lerp_points(a: list[dict], b: list[dict], t: float) -> list[dict]:
    t = float(np.clip(t, 0, 1))
    return [{**left, "x": (1-t)*left["x"] + t*right["x"], "y": (1-t)*left["y"] + t*right["y"]} for left, right in zip(a, b)]

def interpolate_points(keyframes: Sequence[Keyframe], frame_id: int) -> list[dict]:
    if frame_id <= keyframes[0]["frame"]: return list(keyframes[0]["points"])
    if frame_id >= keyframes[-1]["frame"]: return list(keyframes[-1]["points"])
    for left, right in zip(keyframes, keyframes[1:]):
        if left["frame"] <= frame_id <= right["frame"]:
            return _lerp_points(left["points"], right["points"], (frame_id-left["frame"])/(right["frame"]-left["frame"]))
    return list(keyframes[-1]["points"])

def matrix_from_points(
    points: Sequence[dict],
    dst_w: float = COURT_WIDTH_M,
    dst_h: float = COURT_HEIGHT_M,
) -> np.ndarray:
    src = np.asarray([[point["x"], point["y"]] for point in points], dtype=np.float32)
    dst = np.asarray([[point["court_x"] * dst_w, point["court_y"] * dst_h] for point in points], dtype=np.float32)
    if len(points) == 4:
        return cv2.getPerspectiveTransform(src, dst)
    matrix, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if matrix is None or int(mask.sum()) < 4: raise ValueError("多点单应性估计失败，请检查各点是否对应同一条球场线")
    return matrix

def get_matrix(
    keyframes: Sequence[Keyframe],
    frame_id: int,
    dst_w: float = COURT_WIDTH_M,
    dst_h: float = COURT_HEIGHT_M,
) -> np.ndarray:
    return matrix_from_points(interpolate_points(keyframes, int(frame_id)), dst_w, dst_h)


def court_polygon_in_source(
    keyframes: Sequence[Keyframe],
    frame_id: int,
    court_width_m: float = COURT_WIDTH_M,
    court_height_m: float = COURT_HEIGHT_M,
) -> np.ndarray:
    """将标准篮球场矩形反投影回当前视频帧，供裁剪器生成自动场内 mask。"""
    matrix = get_matrix(keyframes, frame_id, court_width_m, court_height_m)
    return court_polygon_from_matrix(matrix, court_width_m, court_height_m)


def court_polygon_from_matrix(
    matrix: np.ndarray,
    court_width_m: float = COURT_WIDTH_M,
    court_height_m: float = COURT_HEIGHT_M,
) -> np.ndarray:
    """将给定的像素→球场米制矩阵反投影为视频像素中的球场四边形。"""
    try:
        inverse = np.linalg.inv(matrix)
    except np.linalg.LinAlgError as exc:
        raise ValueError("场地单应矩阵不可逆，请重新标定可见地标") from exc
    court_polygon = np.asarray(
        [[[0.0, 0.0], [court_width_m, 0.0], [court_width_m, court_height_m], [0.0, court_height_m]]],
        dtype=np.float32,
    )
    polygon = cv2.perspectiveTransform(court_polygon, inverse).reshape(-1, 2)
    if not np.isfinite(polygon).all():
        raise ValueError("场地范围反投影失败，请重新标定可见地标")
    return polygon


def is_point_on_court(x: float, y: float) -> bool:
    """判断米制脚点是否位于 FIBA 28×15 米场地（含边线）内。"""
    return 0.0 <= float(x) <= COURT_WIDTH_M and 0.0 <= float(y) <= COURT_HEIGHT_M

def remap_keyframe_times(keyframes: List[Keyframe], fps: float) -> List[Keyframe]:
    remapped = []
    for keyframe in keyframes:
        item = dict(keyframe)
        if fps > 0 and item.get("time") is not None: item["frame"] = int(round(float(item["time"]) * fps))
        remapped.append(item)
    by_frame = {int(item["frame"]): item for item in remapped}
    return [by_frame[frame] for frame in sorted(by_frame)]
