from collections import defaultdict
from unittest.mock import patch

import services.task_manager as task_manager_module
from services.task_manager import TaskManager


class FakeTask:
    def __init__(self):
        self.status = "processing"
        self.progress = 20
        self.currentFrame = 12
        self.resultPath = None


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
        self.committed = False

    def query(self, *_args):
        return FakeQuery(self.task)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def close(self):
        pass


def make_manager_with_fake_db():
    task = FakeTask()
    session = FakeSession(task)
    manager = TaskManager.__new__(TaskManager)
    manager.tasks = defaultdict(dict, {
        "task-1": {"status": "processing", "progress": 20.0, "current_frame": 12, "result_path": None}
    })
    return manager, task, session


def test_complete_task_sets_completed_and_100_percent():
    manager, task, session = make_manager_with_fake_db()
    with patch.object(task_manager_module, "SessionLocal", return_value=session):
        assert manager.complete_task("task-1", "/results/reports/task-1")
        assert manager.tasks["task-1"]["status"] == "completed"
        assert manager.tasks["task-1"]["progress"] == 100.0
        assert task.status == "completed"
        assert task.progress == 100
        assert session.committed


def test_fail_task_persists_an_error_status():
    manager, task, session = make_manager_with_fake_db()
    with patch.object(task_manager_module, "SessionLocal", return_value=session):
        assert manager.fail_task("task-1", "postprocessing failed")
        assert manager.tasks["task-1"]["status"] == "failed"
        assert manager.tasks["task-1"]["error"] == "postprocessing failed"
        assert task.status == "failed"
        assert session.committed
