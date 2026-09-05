from sqlalchemy import Column, Integer, String, Text
from .base import Base

class Task(Base):
    """视频分析任务表 — 记录每次上传视频的分析状态和结果"""
    __tablename__ = "tasks"

    taskId = Column(String(100), primary_key=True)
    videoPath = Column(Text, nullable=False)
    status = Column(String(50), default="processing")
    progress = Column(Integer, default=0)
    currentFrame = Column(Integer, default=0)
    resultPath = Column(Text,default=None)
    contestName = Column(String(100), default=None)
    taskTime = Column(String(100), default=None)
    margin = Column(Integer, default=None)
    cameraMode = Column(String(32), default="manual_keyframes")
    # 可选关联一场已导入的官方比赛技术统计；旧任务保持为空。
    matchId = Column(Integer, nullable=True, default=None)
    # 视频所属比赛节次：1-4；为空表示训练片段、加时或尚未指定。
    period = Column(Integer, nullable=True, default=None)
    # keyframe calibration JSON can be large; must not be String(100)
    coordinates = Column(Text, default=None)
