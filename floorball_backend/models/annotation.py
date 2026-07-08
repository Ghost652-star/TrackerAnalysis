from sqlalchemy import Column, Integer, String, Text, ForeignKey, JSON
from .base import Base

class Annotation(Base):
    __tablename__ = "annotations"

    annotationId = Column(Integer, primary_key=True, autoincrement=True)
    taskId = Column(String(100), ForeignKey("tasks.taskId"), nullable=False)
    key = Column(String(50), nullable=False) # 这个是need_annotation表中的annotationId
    frameId = Column(Integer, nullable=False)
    trackId = Column(Integer, nullable=False)
    tlwh = Column(JSON, nullable=False)  # 存储 bbox (top-left x, y, width, height)
    framePath = Column(Text, nullable=False)
    targetImagePath = Column(Text, nullable=False)

    action = Column(String(50), nullable=False) # 标注类型（如 "assign", "keep_new", "ignore"）
    assignedTrackId = Column(Integer)
    role = Column(String(50)) # 标注人员角色 角色Red Player、Blue Player、Referee、Red Goalkeeper、Blue Goalkeeper，一般keep_new时候填写