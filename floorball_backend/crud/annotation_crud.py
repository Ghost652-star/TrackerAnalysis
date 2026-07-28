from sqlalchemy.orm import Session
from models.annotation import Annotation

def create_annotation(db: Session, task_id: str, key: str, action: str, assigned_track_id: int, role: str, frame_id: int, track_id: int, tlwh: dict, frame_path: str, target_image_path: str):
    """创建人工标注记录（action 为 None 时默认为 keep_new）"""
    if action is None:
        db_annotation = Annotation(taskId=task_id, key=key, action="keep_new", assignedTrackId=assigned_track_id, role=role,
                                   frameId=frame_id, trackId=track_id, tlwh=tlwh, framePath=frame_path,
                                   targetImagePath=target_image_path)
    else:
        db_annotation = Annotation(taskId=task_id, key=key, action=action, assignedTrackId=assigned_track_id, role=role, frameId=frame_id, trackId=track_id, tlwh=tlwh, framePath=frame_path, targetImagePath=target_image_path)
    db.add(db_annotation)
    db.commit()
    db.refresh(db_annotation)
    return db_annotation

def get_annotation(db: Session, annotation_id: int):
    """通过 annotationId 查询标注"""
    return db.query(Annotation).filter(Annotation.annotationId == annotation_id).first()


def get_annotation_from_key(db: Session, key: int):
    """通过 need_annotation 的 key（原始 annotationId）查询标注"""
    return db.query(Annotation).filter(Annotation.key == key).first()


def update_annotation(db: Session, annotation_id: int, task_id: str, key: str, action: str, assigned_track_id: int, role: str, frame_id: int, track_id: int, tlwh: dict, frame_path: str, target_image_path: str):
    """人工校正后更新标注的 action/role/assigned_track_id"""
    db_annotation = db.query(Annotation).filter(Annotation.annotationId == annotation_id).first()
    if db_annotation:
        db_annotation.taskId = task_id
        db_annotation.key = key
        db_annotation.action = action
        db_annotation.assignedTrackId = assigned_track_id
        db_annotation.role = role
        db_annotation.frameId = frame_id
        db_annotation.trackId = track_id
        db_annotation.tlwh = tlwh
        db_annotation.framePath = frame_path
        db_annotation.targetImagePath = target_image_path
        db.commit()
        db.refresh(db_annotation)
    return db_annotation

def delete_annotation(db: Session, annotation_id: int):
    """删除标注记录"""
    db_annotation = db.query(Annotation).filter(Annotation.annotationId == annotation_id).first()
    if db_annotation:
        db.delete(db_annotation)
        db.commit()
    return db_annotation


def update_annotation_action(db: Session, annotation_id: int, action: str, assigned_track_id: int, role: str):
    """仅更新标注的 action、assigned_track_id 和 role（不更新其他字段）"""
    db_annotation = db.query(Annotation).filter(Annotation.annotationId == annotation_id).first()
    if db_annotation:
        db_annotation.action = action
        db_annotation.assignedTrackId = assigned_track_id
        db_annotation.role = role
        db.commit()
        db.refresh(db_annotation)
    return db_annotation