from sqlalchemy import Column, Integer, String, Text
from .base import Base

class Task(Base):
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
    # keyframe calibration JSON can be large; must not be String(100)
    coordinates = Column(Text, default=None)
