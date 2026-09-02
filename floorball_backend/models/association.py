from sqlalchemy import Column, Integer, JSON, Text, ForeignKey, String
from models.base import Base

class Association(Base):
    """球员关联表 — 记录任务中的 track_id 与球员数据库 player_id 的对应关系"""
    __tablename__ = "associations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    taskId = Column(String(100), nullable=False)
    trackId = Column(Integer, nullable=False)
    # 旧球员库关联可为空：只使用单场技术统计时无需先创建 players 记录。
    playerId = Column(Integer, nullable=True)
    matchPlayerStatId = Column(Integer, nullable=True)
