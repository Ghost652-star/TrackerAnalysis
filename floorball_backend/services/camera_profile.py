"""相机标定配置的读取、校验与去畸变工具。"""

import json
import re
from pathlib import Path

import cv2
import numpy as np

from config import settings

_CAMERA_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class CameraProfileError(ValueError):
    """相机标定配置不可用时抛出，消息可直接反馈给前端。"""


def _profile_path(camera_id: str) -> Path:
    if not _CAMERA_ID_RE.fullmatch(camera_id or ""):
        raise CameraProfileError("相机配置名称只能包含字母、数字、下划线或连字符。")
    return Path(settings.CAMERA_PROFILE_DIR) / f"{camera_id}.json"


def list_camera_profiles() -> list[dict]:
    """返回供上传页面选择的标定配置摘要，不暴露无关原始数据。"""
    profiles: list[dict] = []
    for path in sorted(Path(settings.CAMERA_PROFILE_DIR).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            profiles.append({
                "camera_id": data.get("camera_id", path.stem),
                "image_size": data.get("image_size"),
                "rms_error_px": data.get("rms_error_px"),
                "accepted_frames": data.get("accepted_frames", 0),
            })
        except (OSError, json.JSONDecodeError):
            # 单个损坏文件不应导致上传页无法打开。
            continue
    return profiles


def load_camera_profile(camera_id: str) -> dict:
    """加载并严格校验 OpenCV 标准针孔模型的标定 JSON。"""
    path = _profile_path(camera_id)
    if not path.is_file():
        raise CameraProfileError(f"未找到相机标定配置：{camera_id}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        matrix = np.asarray(data["camera_matrix"], dtype=np.float64)
        distortion = np.asarray(data["distortion_coefficients"], dtype=np.float64).reshape(-1, 1)
        width, height = (int(v) for v in data["image_size"])
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        raise CameraProfileError(f"相机配置格式无效：{camera_id}") from exc

    if matrix.shape != (3, 3) or distortion.size < 4 or width <= 0 or height <= 0:
        raise CameraProfileError(f"相机配置参数无效：{camera_id}")
    return {
        "camera_id": camera_id,
        "camera_matrix": matrix,
        "distortion_coefficients": distortion,
        "image_size": (width, height),
    }


def make_undistort_maps(profile: dict, frame_size: tuple[int, int]):
    """为指定分辨率预计算 remap 查找表，避免逐帧重复求解。"""
    if tuple(profile["image_size"]) != tuple(frame_size):
        expected = "×".join(map(str, profile["image_size"]))
        actual = "×".join(map(str, frame_size))
        raise CameraProfileError(
            f"视频分辨率为 {actual}，与配置 {profile['camera_id']} 的 {expected} 不一致；"
            "请用同一分辨率、同一镜头录制比赛视频。"
        )
    return cv2.initUndistortRectifyMap(
        profile["camera_matrix"],
        profile["distortion_coefficients"],
        None,
        profile["camera_matrix"],
        frame_size,
        cv2.CV_16SC2,
    )


def undistort_points(points: list[dict], profile: dict, margin: int) -> list[dict]:
    """把带边框坐标的人工场地角点转换到去畸变后视频的坐标系。"""
    if not points:
        return points
    raw = np.asarray(
        [[[float(point["x"]) - margin, float(point["y"]) - margin]] for point in points],
        dtype=np.float64,
    )
    corrected = cv2.undistortPoints(
        raw,
        profile["camera_matrix"],
        profile["distortion_coefficients"],
        P=profile["camera_matrix"],
    ).reshape(-1, 2)
    return [
        {**point, "x": float(x + margin), "y": float(y + margin)}
        for point, (x, y) in zip(points, corrected)
    ]
