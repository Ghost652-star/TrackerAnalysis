"""Quick check for keyframe homography helpers. Run from floorball_backend:

    python scripts/verify_homography.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.homography import get_matrix, parse_calibration, interpolate_points

legacy = json.dumps(
    [{"x": 100, "y": 50}, {"x": 500, "y": 40}, {"x": 520, "y": 400}, {"x": 80, "y": 410}]
)
kf = parse_calibration(legacy)
assert len(kf) == 1 and kf[0]["frame"] == 0
print("legacy OK:", kf)

multi = json.dumps(
    {
        "keyframes": [
            {
                "frame": 0,
                "points": [
                    {"x": 100, "y": 50},
                    {"x": 500, "y": 40},
                    {"x": 520, "y": 400},
                    {"x": 80, "y": 410},
                ],
            },
            {
                "frame": 100,
                "points": [
                    {"x": 200, "y": 60},
                    {"x": 600, "y": 50},
                    {"x": 620, "y": 420},
                    {"x": 180, "y": 430},
                ],
            },
        ]
    }
)
kfs = parse_calibration(multi)
mid = interpolate_points(kfs, 50)
assert abs(mid[0][0] - 150) < 1e-6
H0 = get_matrix(kfs, 0, 640, 480)
H50 = get_matrix(kfs, 50, 640, 480)
H100 = get_matrix(kfs, 100, 640, 480)
print("mid points OK:", mid[0])
print("H0[0,0]=", float(H0[0, 0]), "H50[0,0]=", float(H50[0, 0]), "H100[0,0]=", float(H100[0, 0]))
print("verify_homography: PASS")
