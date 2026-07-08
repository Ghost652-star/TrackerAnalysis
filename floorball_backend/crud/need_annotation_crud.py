from sqlalchemy.orm import Session
from models.need_annotation import NeedAnnotation

def create_annotation(db: Session, task_id: str, frame_id: int, track_id: int, tlwh, frame_path: str, target_image_path: str):
    """ 添加新的标注任务 """
    db_annotation = NeedAnnotation(
        taskId=task_id,
        frameId=frame_id,
        trackId=track_id,
        tlwh=tlwh,
        framePath=frame_path,
        targetImagePath=target_image_path,
        status="pending",

    )
    db.add(db_annotation)
    db.commit()
    db.refresh(db_annotation)
    return db_annotation

def get_need_annotation(db: Session, annotation_id: int):
    """ 获取单个标注 """
    return db.query(NeedAnnotation).filter(NeedAnnotation.annotationId == annotation_id).first()

def get_pending_annotations(db: Session):
    """ 获取所有待标注任务 """
    return db.query(NeedAnnotation).filter(NeedAnnotation.status == "pending").all()

def get_annotations(db: Session , task_id: str):
    """ 获取所有任务 """
    return db.query(NeedAnnotation).filter(NeedAnnotation.taskId == task_id).all()

def update_annotation_status(db: Session, annotation_id: int, status: str):
    """ 更新标注状态 """
    db_annotation = db.query(NeedAnnotation).filter(NeedAnnotation.annotationId == annotation_id).first()
    if db_annotation:
        db_annotation.status = status
        db.commit()
        db.refresh(db_annotation)
    return db_annotation

def delete_annotation(db: Session, annotation_id: int):
    """ 删除标注任务 """
    db_annotation = db.query(NeedAnnotation).filter(NeedAnnotation.annotationId == annotation_id).first()
    if db_annotation:
        db.delete(db_annotation)
        db.commit()
    return db_annotation

def complete_annotation(db: Session, annotation_id: int):
    """ 完成标注任务 """
    db_annotation = db.query(NeedAnnotation).filter(NeedAnnotation.annotationId == annotation_id).first()
    if db_annotation:
        db_annotation.status = "completed"
        db.commit()
        db.refresh(db_annotation)
    return db_annotation

def update_predict_role(db: Session, annotation_id: int, predict_role: str):
    """ 更新预测角色 """
    db_annotation = db.query(NeedAnnotation).filter(NeedAnnotation.annotationId == annotation_id).first()
    if db_annotation:
        db_annotation.predict_role = predict_role
        db.commit()
        db.refresh(db_annotation)
    return db_annotation