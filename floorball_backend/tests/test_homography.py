import json

import cv2
import numpy as np

from services.homography import (
    court_polygon_in_source,
    is_point_on_court,
    parse_calibration,
)


VISIBLE_LANDMARKS = [
    {"id": "top_mid", "x": 100, "y": 60, "court_x": 0.5, "court_y": 0.0},
    {"id": "bottom_mid", "x": 100, "y": 300, "court_x": 0.5, "court_y": 1.0},
    {"id": "center", "x": 100, "y": 180, "court_x": 0.5, "court_y": 0.5},
    {"id": "left_lane_top", "x": 50, "y": 140, "court_x": 5.8 / 28, "court_y": 5.05 / 15},
    {"id": "left_lane_bottom", "x": 50, "y": 220, "court_x": 5.8 / 28, "court_y": 9.95 / 15},
    {"id": "right_lane_top", "x": 150, "y": 140, "court_x": 22.2 / 28, "court_y": 5.05 / 15},
    {"id": "right_lane_bottom", "x": 150, "y": 220, "court_x": 22.2 / 28, "court_y": 9.95 / 15},
    {"id": "center_circle_top", "x": 100, "y": 120, "court_x": 0.5, "court_y": (7.5 - 1.8) / 15},
]


def test_new_calibration_accepts_eight_non_corner_landmarks():
    keyframes = parse_calibration(json.dumps({"keyframes": [{"frame": 0, "points": VISIBLE_LANDMARKS}]}))

    assert len(keyframes) == 1
    assert [point["id"] for point in keyframes[0]["points"]] == [point["id"] for point in VISIBLE_LANDMARKS]


def test_legacy_four_corner_calibration_is_still_supported():
    keyframes = parse_calibration(json.dumps([
        {"x": 0, "y": 0},
        {"x": 280, "y": 0},
        {"x": 280, "y": 150},
        {"x": 0, "y": 150},
    ]))

    assert [(point["court_x"], point["court_y"]) for point in keyframes[0]["points"]] == [
        (0, 0), (1, 0), (1, 1), (0, 1)
    ]


def test_projected_court_polygon_round_trips_to_video_space():
    source_corners = np.array([[[20, 10], [300, 30], [280, 180], [10, 160]]], dtype=np.float32)
    court_corners = np.array([[[0, 0], [28, 0], [28, 15], [0, 15]]], dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(source_corners.reshape(4, 2), court_corners.reshape(4, 2))
    points = [
        {"id": f"point_{index}", "x": float(x), "y": float(y), "court_x": float(cx / 28), "court_y": float(cy / 15)}
        for index, ((x, y), (cx, cy)) in enumerate(zip(source_corners.reshape(4, 2), court_corners.reshape(4, 2)))
    ]

    polygon = court_polygon_in_source([{"frame": 0, "points": points}], 0)

    assert polygon.shape == (4, 2)
    assert np.isfinite(polygon).all()
    assert np.allclose(polygon, source_corners.reshape(4, 2), atol=1e-3)
    assert np.isfinite(matrix).all()


def test_standard_court_boundary_includes_edges_and_rejects_outside():
    assert is_point_on_court(0, 0)
    assert is_point_on_court(28, 15)
    assert not is_point_on_court(28.01, 7.5)
