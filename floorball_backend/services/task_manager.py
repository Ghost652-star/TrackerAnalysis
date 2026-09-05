import datetime
from collections import defaultdict
import os
from config import settings
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from models.task import Task
from models.base import SessionLocal

class TaskManager:
    """管理视频分析任务的生命周期：创建→进度更新→完成/失败。
    同时维护内存中的状态缓存和 MySQL 中的持久化记录。"""
    def __init__(self):
        self.tasks = defaultdict(dict)
        reports_dir = settings.result_path("reports")
        if not os.path.isdir(reports_dir):
            return
        all_task_ids = os.listdir(reports_dir)
        for task_id in all_task_ids:
            self.tasks[task_id] = {
                "status": "completed",
                "progress": 100.0,
                "current_frame": 0,
                "result_path": f"/results/reports/{task_id}"
            }

        # 如果sql，不需要这个初始化

    def create_task(
        self,
        task_id: str,
        video_path: str,
        margin: int,
        coordinates: str,
        contest_name: str = None,
        camera_mode: str = "manual_keyframes",
        match_id: int | None = None,
        period: int | None = None,
    ):
        """创建新任务：向数据库插入一条 Task 记录并在内存中注册"""
        db = SessionLocal()

        currentTime = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


        new_task = Task(taskId=task_id,
                        videoPath=video_path,
                        status="pending",
                        progress=0,
                        currentFrame=0,
                        contestName=contest_name or task_id,
                        taskTime=currentTime,
                        margin=margin,
                        cameraMode=camera_mode,
                        matchId=match_id,
                        period=period,
                        coordinates=coordinates)
        try:
            db.add(new_task)
            db.commit()
            db.refresh(new_task)
            self.tasks[new_task.taskId] = {
                "status": "pending",
                "progress": 0.0,
                "current_frame": 0,
                "result_path": None
            }
            return new_task.taskId  # 返回任务 ID
        except SQLAlchemyError as e:
            db.rollback()
            print(f"数据库错误(create_task): {e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            db.close()

    def update_progress(self, task_id, current_frame, total_frames,status):
        """更新任务处理进度（同步内存缓存和数据库）"""
        total_frames = max(int(total_frames), 1)
        progress = (current_frame / total_frames) * 100
        self.tasks[task_id]["status"] = status
        self.tasks[task_id]["progress"] = round(progress, 2)
        self.tasks[task_id]["current_frame"] = current_frame

        # sql
        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.taskId == task_id).first()
            if not task:
                return False
            progress = (current_frame / total_frames) * 100
            task.status = status
            task.progress = round(progress, 2)
            task.currentFrame = current_frame
            db.commit()
            return True
        except SQLAlchemyError as e:
            db.rollback()
            print(f"数据库错误: {e}")
            return False
        finally:
            db.close()


    def complete_task(self, task_id, result_path):
        """标记任务为已完成，写入结果路径"""
        self.tasks[task_id]["status"] = "completed"
        self.tasks[task_id]["progress"] = 100.0
        self.tasks[task_id]["result_path"] = result_path

        # sql
        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.taskId == task_id).first()
            if not task:
                return False
            task.status = "completed"
            task.progress = 100
            task.resultPath = result_path
            db.commit()
            return True
        except SQLAlchemyError as e:
            db.rollback()
            print(f"数据库错误: {e}")
            return False
        finally:
            db.close()

    def fail_task(self, task_id, error_message: str):
        """标记任务失败，避免前端持续等待，并在进程内保留可读错误信息。"""
        task_state = self.tasks[task_id]
        task_state["status"] = "failed"
        task_state["progress"] = 0.0
        task_state["error"] = str(error_message)

        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.taskId == task_id).first()
            if not task:
                return False
            task.status = "failed"
            db.commit()
            return True
        except SQLAlchemyError as e:
            db.rollback()
            print(f"数据库错误(fail_task): {e}")
            return False
        finally:
            db.close()

    def get_task(self, task_id):
        """从数据库查询任务详情"""
        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.taskId == task_id).first()
            return task if task else None
        except SQLAlchemyError as e:
            print(f"数据库错误: {e}")
            return None
        finally:
            db.close()

task_manager = TaskManager()  # 全局单例
