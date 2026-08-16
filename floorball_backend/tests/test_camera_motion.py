import cv2
import numpy as np

from services.camera_motion import CameraMotionTracker


def translated_dot_frames(dx: int, dy: int):
    previous = np.zeros((240, 320, 3), dtype=np.uint8)
    rng = np.random.default_rng(7)
    for x, y in rng.integers([30, 30], [290, 210], size=(80, 2)):
        cv2.circle(previous, (int(x), int(y)), 2, (255, 255, 255), -1)
    transform = np.float32([[1, 0, dx], [0, 1, dy]])
    current = cv2.warpAffine(previous, transform, (320, 240))
    return previous, current


def project(matrix, point):
    source = np.asarray([[point]], dtype=np.float32)
    return cv2.perspectiveTransform(source, matrix)[0, 0]


def test_tracker_keeps_court_coordinate_stable_after_known_translation():
    tracker = CameraMotionTracker(np.eye(3, dtype=np.float64))
    previous, current = translated_dot_frames(dx=12, dy=-5)

    matrix = tracker.update(previous, current)

    assert matrix is not None
    assert np.allclose(project(matrix, (112, 95)), (100, 100), atol=1.0)


def test_tracker_returns_none_for_untrackable_frames():
    tracker = CameraMotionTracker(np.eye(3, dtype=np.float64), max_lost_frames=2)
    blank = np.zeros((200, 300, 3), dtype=np.uint8)

    assert tracker.update(blank, blank) is None
    assert tracker.update(blank, blank) is None
    assert tracker.update(blank, blank) is None
    assert tracker.disabled
