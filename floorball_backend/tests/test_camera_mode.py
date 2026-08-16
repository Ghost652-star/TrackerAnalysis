from collections import defaultdict
from unittest.mock import patch

import services.task_manager as task_manager_module
from services.camera_mode import normalize_camera_mode
from services.task_manager import TaskManager


class FakeTask:
    def __init__(self):
        self.cameraMode = None


class FakeQuery:
    def __init__(self, task):
        self.task = task

    def filter(self, *_args):
        return self

    def first(self):
        return self.task


class FakeSession:
    def __init__(self, task):
        self.task = task

    def add(self, task):
        self.task = task

    def commit(self):
        pass

    def refresh(self, _task):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_normalize_camera_mode_defaults_to_manual():
    assert normalize_camera_mode(None) == "manual_keyframes"


def test_normalize_camera_mode_rejects_unknown_value():
    try:
        normalize_camera_mode("broadcast")
    except ValueError as exc:
        assert "camera_mode" in str(exc)
    else:
        raise AssertionError("unknown camera mode must be rejected")


def test_create_task_persists_follow_pan_mode():
    manager = TaskManager.__new__(TaskManager)
    manager.tasks = defaultdict(dict)
    session = FakeSession(FakeTask())
    with patch.object(task_manager_module, "SessionLocal", return_value=session):
        task_id = manager.create_task(
            "task-1", "video.mp4", 10, "[]", "contest", camera_mode="follow_pan"
        )

    assert task_id == "task-1"
    assert session.task.cameraMode == "follow_pan"
