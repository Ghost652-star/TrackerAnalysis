from sqlalchemy.orm import Session
from models.association import Association
from typing import List, Optional

def create_association(db: Session, task_id: str, track_id: int, player_id: Optional[int]):
    """
    创建新的关联 (track_id <-> player_id)
    """
    new_association = Association(
        taskId=task_id,
        trackId=track_id,
        playerId=player_id
    )
    db.add(new_association)
    db.commit()
    db.refresh(new_association)
    return new_association


def get_associations_by_task(db: Session, task_id: str) -> List[Association]:
    """
    获取某个任务下的所有轨迹与球员的关联
    """
    return db.query(Association).filter(Association.taskId == task_id).all()

def get_associations_by_playerId(db: Session, player_id: int) -> List[Association]:
    """
    获取某个球员的所有轨迹关联
    """
    return db.query(Association).filter(Association.playerId == player_id).all()

def update_association(db: Session, association_id: int, player_id: Optional[int]):
    """
    更新指定轨迹的球员 ID
    """
    association = db.query(Association).filter(Association.id == association_id).first()
    if association:
        association.playerId = player_id
        db.commit()
        db.refresh(association)
    return association

def delete_association(db: Session, association_id: int):
    """
    删除轨迹与球员的关联
    """
    association = db.query(Association).filter(Association.id == association_id).first()
    if association:
        db.delete(association)
        db.commit()
    return association
