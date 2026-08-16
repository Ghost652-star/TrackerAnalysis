"""单机位连续平移/轻微变焦的场地背景运动估计。"""
from __future__ import annotations

import cv2
import numpy as np


class CameraMotionTracker:
    """将相邻视频帧的背景运动累积为“像素 → 球场米制坐标”映射。"""

    def __init__(self, initial_matrix: np.ndarray, max_lost_frames: int = 30):
        self.matrix = np.asarray(initial_matrix, dtype=np.float64)
        self.max_lost_frames = max_lost_frames
        self.lost_frames = 0
        self.disabled = False

    @staticmethod
    def _gray(frame: np.ndarray) -> np.ndarray:
        return frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    def reset(self, matrix: np.ndarray) -> None:
        self.matrix = np.asarray(matrix, dtype=np.float64)
        self.lost_frames = 0
        self.disabled = False

    def update(self, previous_frame: np.ndarray, current_frame: np.ndarray) -> np.ndarray | None:
        """返回当前帧映射；无法可靠估计时返回 None，避免错误累计。"""
        if self.disabled:
            return None
        previous = self._gray(previous_frame)
        current = self._gray(current_frame)
        corners = cv2.goodFeaturesToTrack(
            previous,
            maxCorners=300,
            qualityLevel=0.01,
            minDistance=7,
            blockSize=7,
        )
        if corners is None or len(corners) < 12:
            return self._mark_lost()

        tracked, status, _ = cv2.calcOpticalFlowPyrLK(
            previous,
            current,
            corners,
            None,
            winSize=(21, 21),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01),
        )
        if tracked is None or status is None:
            return self._mark_lost()

        matched = status.reshape(-1).astype(bool)
        source = corners.reshape(-1, 2)[matched]
        destination = tracked.reshape(-1, 2)[matched]
        if len(source) < 12:
            return self._mark_lost()

        motion, inlier_mask = cv2.findHomography(source, destination, cv2.RANSAC, 2.0)
        if motion is None or inlier_mask is None or int(inlier_mask.sum()) < 8:
            return self._mark_lost()
        try:
            inverse_motion = np.linalg.inv(motion)
        except np.linalg.LinAlgError:
            return self._mark_lost()

        self.matrix = self.matrix @ inverse_motion
        self.matrix /= self.matrix[2, 2]
        self.lost_frames = 0
        return self.matrix.copy()

    def _mark_lost(self) -> None:
        self.lost_frames += 1
        if self.lost_frames > self.max_lost_frames:
            self.disabled = True
        return None
