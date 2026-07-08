from sqlalchemy import Column, Integer, String, Text, ForeignKey
from sqlalchemy.dialects.mysql import JSON
from .base import Base

class NeedAnnotation(Base):
    __tablename__ = "need_annotations"

    annotationId = Column(Integer, primary_key=True, autoincrement=True)
    taskId = Column(String(100) , nullable=False)
    frameId = Column(Integer, nullable=False)
    trackId = Column(Integer, nullable=False)
    tlwh = Column(JSON, nullable=False)  # 存储 bbox (top-left x, y, width, height)
    predict_role = Column(String(50), nullable=True)  # 预测的角色
    framePath = Column(Text, nullable=False)
    targetImagePath = Column(Text, nullable=False)
    status = Column(String(50), default="pending")  # 状态：pending/completed
