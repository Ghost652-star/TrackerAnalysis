"""摄像模式的共享常量和输入验证。"""

MANUAL_KEYFRAMES = "manual_keyframes"
FOLLOW_PAN = "follow_pan"
VALID_CAMERA_MODES = {MANUAL_KEYFRAMES, FOLLOW_PAN}


def normalize_camera_mode(camera_mode: str | None) -> str:
    """返回兼容的摄像模式，缺省时沿用历史手动标定处理链。"""
    mode = camera_mode or MANUAL_KEYFRAMES
    if mode not in VALID_CAMERA_MODES:
        raise ValueError(f"unsupported camera_mode: {mode}")
    return mode
