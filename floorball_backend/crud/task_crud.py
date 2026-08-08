from sqlalchemy.orm import Session
from models.task import Task
from models.annotation import Annotation
from models.need_annotation import NeedAnnotation
from models.association import Association
from models.player_results import player_results


def create_task(db: Session,
                video_path: str,
                status: str,
                progress: int,
                current_frame: int,
                result_path: str,
                contestName: str,
                tastTime: str,
                ):
    db_task = Task(
        videoPath=video_path,
        status=status,
        progress=progress,
        currentFrame=current_frame,
        resultPath=result_path,
        contestName=contestName,
        tastTime=tastTime
    )

    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task

def get_task(db: Session, task_id: str):
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if not task:
        return None
    return {
            "taskId": task.taskId,
            "videoPath": task.videoPath,
            "status": task.status,
            "progress": task.progress,
            "currentFrame": task.currentFrame,
            "resultPath": task.resultPath,
            "contestName": task.contestName,
            "taskTime": task.taskTime,
            "margin": task.margin,
            "coordinates": task.coordinates
        }

def get_all_tasks(db: Session):
    tasks = db.query(Task).all()
    return [
        {
            "taskId": task.taskId,
            "videoPath": task.videoPath,
            "status": task.status,
            "progress": task.progress,
            "currentFrame": task.currentFrame,
            "resultPath": task.resultPath,
            "contestName": task.contestName,
            "taskTime": task.taskTime,
            "margin": task.margin,
            "coordinates": task.coordinates
        }
        for task in tasks
    ]


def update_task(db: Session, task_id: str, video_path: str = None, status: str = None, progress: int = None,
                current_frame: int = None, result_path: str = None, contest_name: str = None):
    db_task = db.query(Task).filter(Task.taskId == task_id).first()
    if db_task:
        if video_path is not None:
            db_task.videoPath = video_path
        if status is not None:
            db_task.status = status
        if progress is not None:
            db_task.progress = progress
        if current_frame is not None:
            db_task.currentFrame = current_frame
        if result_path is not None:
            db_task.resultPath = result_path
        if contest_name is not None:
            db_task.contestName = contest_name

        db.commit()
        db.refresh(db_task)

    return db_task


def delete_task(db: Session, task_id: str):
    db_task = db.query(Task).filter(Task.taskId == task_id).first()
    if not db_task:
        return None

    # 先删关联数据，避免外键约束导致删除失败
    db.query(Annotation).filter(Annotation.taskId == task_id).delete(synchronize_session=False)
    db.query(NeedAnnotation).filter(NeedAnnotation.taskId == task_id).delete(synchronize_session=False)
    db.query(Association).filter(Association.taskId == task_id).delete(synchronize_session=False)
    db.query(player_results).filter(player_results.taskId == task_id).delete(synchronize_session=False)
    db.delete(db_task)
    db.commit()
    return db_task