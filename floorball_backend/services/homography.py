"""Keyframe court calibration and per-frame homography."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Sequence, Tuple, Union

import cv2
import numpy as np

Point = Tuple[float, float]
Keyframe = Dict[str, Any]  # {"frame": int, "points": List[Point]}


def court_axis_bounds(coordinates: Union[str, dict, list]):
    """
    Return (x_max, x_min, y_max, y_min) in pixel space from calibration JSON.

    Supports:
      - legacy: [{x,y} x4]
      - keyframes: {"keyframes":[{"frame", "points":[...]}, ...]}
    For multiple keyframes, uses the union of all corner points (safer under panning).
    """
    data = json.loads(coordinates) if isinstance(coordinates, str) else coordinates
    points = []
    if isinstance(data, dict) and "keyframes" in data:
        for kf in data.get("keyframes") or []:
            pts = kf.get("points") or []
            points.extend(pts)
    elif isinstance(data, list):
        points = data
    else:
        raise ValueError(f"unsupported coordinates format: {type(data)}")

    if len(points) < 4:
        raise ValueError("calibration needs at least 4 points")

    xs, ys = [], []
    for p in points:
        if isinstance(p, dict):
            xs.append(float(p["x"]))
            ys.append(float(p["y"]))
        else:
            xs.append(float(p[0]))
            ys.append(float(p[1]))
    return max(xs), min(xs), max(ys), min(ys)


def parse_calibration(coordinates: str) -> List[Keyframe]:
    """
    Parse upload coordinates into sorted keyframes.

    Accepts:
      - legacy: [{"x":..,"y":..}, x4]
      - new: {"keyframes":[{"frame":0,"points":[...]}, ...]}
    """
    if not coordinates or not str(coordinates).strip():
        raise ValueError("coordinates is empty")

    data = json.loads(coordinates)

    if isinstance(data, dict) and "keyframes" in data:
        raw = data["keyframes"]
        if not isinstance(raw, list) or len(raw) < 1:
            raise ValueError("keyframes must be a non-empty list")
        keyframes: List[Keyframe] = []
        seen = set()
        for item in raw:
            if "time" in item and item["time"] is not None and "frame" not in item:
                # temporary; remapped with real fps in video_processor
                frame = int(round(float(item["time"]) * 30))
            else:
                frame = int(item.get("frame", 0))
            if frame in seen:
                raise ValueError(f"duplicate keyframe frame={frame}")
            seen.add(frame)
            points = _normalize_points(item["points"])
            kf: Keyframe = {"frame": frame, "points": points}
            if "time" in item and item["time"] is not None:
                kf["time"] = float(item["time"])
            keyframes.append(kf)
        keyframes.sort(key=lambda k: k["frame"])
        return keyframes

    if isinstance(data, list) and len(data) == 4:
        return [{"frame": 0, "points": _normalize_points(data)}]

    raise ValueError(
        "coordinates must be a 4-point list or {\"keyframes\":[{frame,points},...]}"
    )


def _normalize_points(points: Sequence[Any]) -> List[Point]:
    if len(points) != 4:
        raise ValueError("each keyframe must have exactly 4 points")
    out: List[Point] = []
    for p in points:
        if isinstance(p, dict):
            out.append((float(p["x"]), float(p["y"])))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            out.append((float(p[0]), float(p[1])))
        else:
            raise ValueError(f"invalid point: {p}")
    return out


def _ordered_src_points(points: Sequence[Point]) -> np.ndarray:
    """
    Match video_processor.process_video convention:
    swap last two points before getPerspectiveTransform.
    Input order expected: TL, TR, BR, BL (as UI provides).
    """
    pts = [list(p) for p in points]
    pts[2], pts[3] = pts[3], pts[2]
    return np.array(pts, dtype=np.float32)


def matrix_from_points(
    points: Sequence[Point], dst_w: float, dst_h: float
) -> np.ndarray:
    src = _ordered_src_points(points)
    dst = np.array(
        [[0, 0], [dst_w, 0], [0, dst_h], [dst_w, dst_h]],
        dtype=np.float32,
    )
    return cv2.getPerspectiveTransform(src, dst)


def _lerp_points(a: Sequence[Point], b: Sequence[Point], t: float) -> List[Point]:
    t = float(np.clip(t, 0.0, 1.0))
    return [
        ((1 - t) * a[i][0] + t * b[i][0], (1 - t) * a[i][1] + t * b[i][1])
        for i in range(4)
    ]


def interpolate_points(keyframes: Sequence[Keyframe], frame_id: int) -> List[Point]:
    """Corner points for frame_id via linear interpolation between bracketing keyframes."""
    if not keyframes:
        raise ValueError("keyframes is empty")

    frame_id = int(frame_id)
    if frame_id <= keyframes[0]["frame"]:
        return list(keyframes[0]["points"])
    if frame_id >= keyframes[-1]["frame"]:
        return list(keyframes[-1]["points"])

    for i in range(len(keyframes) - 1):
        f0 = keyframes[i]["frame"]
        f1 = keyframes[i + 1]["frame"]
        if f0 <= frame_id <= f1:
            if f1 == f0:
                return list(keyframes[i]["points"])
            t = (frame_id - f0) / (f1 - f0)
            return _lerp_points(keyframes[i]["points"], keyframes[i + 1]["points"], t)

    return list(keyframes[-1]["points"])


def nearest_keyframe_points(keyframes: Sequence[Keyframe], frame_id: int) -> List[Point]:
    """MVP crop: use points from the temporally nearest keyframe."""
    if not keyframes:
        raise ValueError("keyframes is empty")
    frame_id = int(frame_id)
    best = min(keyframes, key=lambda k: abs(k["frame"] - frame_id))
    return list(best["points"])


def get_matrix(
    keyframes: Sequence[Keyframe],
    frame_id: int,
    dst_w: float,
    dst_h: float,
) -> np.ndarray:
    points = interpolate_points(keyframes, frame_id)
    return matrix_from_points(points, dst_w, dst_h)


def remap_keyframe_times(keyframes: List[Keyframe], fps: float) -> List[Keyframe]:
    """If keyframes carry time (seconds), recompute frame indices with real FPS."""
    if not keyframes or fps <= 0:
        return keyframes
    remapped: List[Keyframe] = []
    for kf in keyframes:
        new_kf = dict(kf)
        if "time" in kf and kf["time"] is not None:
            new_kf["frame"] = int(round(float(kf["time"]) * float(fps)))
        remapped.append(new_kf)
    remapped.sort(key=lambda k: k["frame"])
    by_frame: Dict[int, Keyframe] = {}
    for kf in remapped:
        by_frame[int(kf["frame"])] = kf
    return [by_frame[f] for f in sorted(by_frame.keys())]
