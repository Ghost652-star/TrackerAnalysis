from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.types import Float

from .base import Base

# 记录单个运动员在单次task中的结果
class player_results(Base):
    """运动员单次比赛数据表 — 存储每个球员在某一任务中的跑动距离、速度、热力图等分析结果"""
    __tablename__ = "player_results"
    id = Column(Integer, primary_key=True, autoincrement=True) # results表主键
    playerId = Column(Integer, nullable=False) # player表主键
    taskId = Column(String(100), nullable=False) # task表主键

    trackPath = Column(Text,) # 运动轨迹路径
    totalMovement = Column(Float,) # 总运动距离
    changeDirectionTimes = Column(Integer,) # 转向次数
    speedList = Column(Text,) # 速度列表
    accelerationList = Column(Text,) # 加速度列表
    highIntensityRunningTime = Column(Float,) # 高强度跑动时间
    heatMapPath = Column(Text,) # 热力区域图路径
    turnTime = Column(Float,) # 转向相对全体转向相对时间