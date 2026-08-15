"""从棋盘格照片或视频生成篮球固定机位的 OpenCV 相机标定配置。"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import settings  # noqa: E402

IMAGE_EXTENSIONS = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}


def parse_pattern(value: str) -> tuple[int, int]:
    try:
        cols, rows = (int(part) for part in value.lower().split("x", maxsplit=1))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("棋盘格规格应为列x行，例如 24x12。") from exc
    if cols < 2 or rows < 2:
        raise argparse.ArgumentTypeError("棋盘格内角点列数和行数都必须至少为 2。")
    return cols, rows


def iter_input_frames(source: Path, frame_step: int, max_samples: int):
    if source.is_dir():
        for path in sorted(path for path in source.iterdir() if path.suffix.lower() in IMAGE_EXTENSIONS):
            image = cv2.imread(str(path))
            if image is not None:
                yield path.name, image
        return

    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise RuntimeError(f"无法打开输入文件：{source}")
    frame_index = 0
    emitted = 0
    while emitted < max_samples:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_index % frame_step == 0:
            yield f"frame_{frame_index}", frame
            emitted += 1
        frame_index += 1
    cap.release()


def find_corners(gray: np.ndarray, pattern: tuple[int, int]):
    flags = cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_NORMALIZE_IMAGE
    ok, corners = cv2.findChessboardCornersSB(gray, pattern, flags)
    if ok:
        return corners.astype(np.float32)
    ok, corners = cv2.findChessboardCorners(gray, pattern)
    if not ok:
        return None
    return cv2.cornerSubPix(
        gray,
        corners,
        (11, 11),
        (-1, -1),
        (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001),
    )


def reprojection_errors(object_points, image_points, camera_matrix, distortion, rvecs, tvecs):
    errors = []
    for obj, image, rvec, tvec in zip(object_points, image_points, rvecs, tvecs):
        projected, _ = cv2.projectPoints(obj, rvec, tvec, camera_matrix, distortion)
        errors.append(float(cv2.norm(image, projected, cv2.NORM_L2) / len(projected)))
    return np.asarray(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="棋盘格图片目录，或录制棋盘格的视频文件")
    parser.add_argument("--pattern", type=parse_pattern, default=(24, 12), help="内角点列x行；本项目棋盘格为 24x12")
    parser.add_argument("--square-mm", type=float, default=30.0, help="每个格子的实际边长（毫米）")
    parser.add_argument("--camera-id", default="basketball_corner", help="配置名称，只能用字母、数字、_ 和 -")
    parser.add_argument("--frame-step", type=int, default=15, help="视频每隔多少帧尝试取一张")
    parser.add_argument("--max-samples", type=int, default=60, help="视频最多尝试多少帧")
    parser.add_argument("--output", type=Path, help="输出 JSON；默认保存到 floorball_backend/camera_profiles")
    args = parser.parse_args()

    if args.square_mm <= 0 or args.frame_step <= 0 or args.max_samples <= 0:
        parser.error("square-mm、frame-step 和 max-samples 必须为正数。")
    if not args.source.exists():
        parser.error(f"输入路径不存在：{args.source}")
    if not all(char.isalnum() or char in "_-" for char in args.camera_id):
        parser.error("camera-id 只能包含字母、数字、下划线或连字符。")

    cols, rows = args.pattern
    board = np.zeros((cols * rows, 3), np.float32)
    board[:, :2] = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2) * args.square_mm
    object_points, image_points, accepted_names = [], [], []
    image_size = None

    for name, frame in iter_input_frames(args.source, args.frame_step, args.max_samples):
        height, width = frame.shape[:2]
        if image_size is None:
            image_size = (width, height)
        if image_size != (width, height):
            print(f"[跳过] {name}: 分辨率不一致")
            continue
        corners = find_corners(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), args.pattern)
        if corners is not None:
            object_points.append(board.copy())
            image_points.append(corners)
            accepted_names.append(name)
            print(f"[采用] {name}")
        else:
            print(f"[跳过] {name}: 未检测到完整棋盘格")

    if len(object_points) < 12:
        raise RuntimeError(f"只检测到 {len(object_points)} 张有效棋盘格；请至少采集 12 张，建议 20–40 张。")

    rms, matrix, distortion, rvecs, tvecs = cv2.calibrateCamera(object_points, image_points, image_size, None, None)
    errors = reprojection_errors(object_points, image_points, matrix, distortion, rvecs, tvecs)
    threshold = max(1.5, float(np.median(errors) + 2 * np.std(errors)))
    keep = errors <= threshold
    if int(keep.sum()) >= 12 and not bool(keep.all()):
        object_points = [item for item, accepted in zip(object_points, keep) if accepted]
        image_points = [item for item, accepted in zip(image_points, keep) if accepted]
        accepted_names = [item for item, accepted in zip(accepted_names, keep) if accepted]
        rms, matrix, distortion, rvecs, tvecs = cv2.calibrateCamera(object_points, image_points, image_size, None, None)
        errors = reprojection_errors(object_points, image_points, matrix, distortion, rvecs, tvecs)

    output = args.output or Path(settings.CAMERA_PROFILE_DIR) / f"{args.camera_id}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "schema_version": 1,
        "camera_id": args.camera_id,
        "model": "opencv_standard",
        "image_size": list(image_size),
        "pattern_size": [cols, rows],
        "square_size_mm": args.square_mm,
        "camera_matrix": matrix.tolist(),
        "distortion_coefficients": distortion.reshape(-1).tolist(),
        "rms_error_px": float(rms),
        "mean_reprojection_error_px": float(errors.mean()),
        "max_reprojection_error_px": float(errors.max()),
        "accepted_frames": len(accepted_names),
        "source": str(args.source),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n标定完成：{output}")
    print(f"有效样本：{len(accepted_names)}，RMS：{rms:.3f}px，平均重投影误差：{errors.mean():.3f}px")
    if rms > 1.0:
        print("警告：RMS 大于 1px，建议补拍更多不同角度、不同画面位置的棋盘格照片。")


if __name__ == "__main__":
    main()
