from sqlalchemy import Column, Integer, String, Text, ForeignKey, JSON
from .base import Base

class Annotation(Base):
    """人工标注结果表 — 保存每次人工校正的操作（keep_new / assign / ignore）"""
    __tablename__ = "annotations"

    annotationId = Column(Integer, primary_key=True, autoincrement=True)
    taskId = Column(String(100), ForeignKey("tasks.taskId"), nullable=False)
    key = Column(String(50), nullable=False) # 这个是need_annotation表中的annotationId
    frameId = Column(Integer, nullable=False)
    trackId = Column(Integer, nullable=False)
    tlwh = Column(JSON, nullable=False)  # 存储 bbox (top-left x, y, width, height)
    framePath = Column(Text, nullable=False)
    targetImagePath = Column(Text, nullable=False)

    action = Column(String(50), nullable=False) # 标注类型："keep_new"（新增角色）/ "assign"（合并track_id）/ "ignore"（忽略）
    assignedTrackId = Column(Integer)  # assign 操作的目标 track_id（合并到已有轨迹）
    role = Column(String(50)) # 人工指定的角色，如 Red Player / Blue Player / Referee / Red GoalKeeper / Blue GoalKeeper
