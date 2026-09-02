from sqlalchemy import Column, Integer, String, Text
from .base import Base

class Player(Base):
    """真实球员档案；单场技术统计与视频分析都通过该档案汇总。"""
    __tablename__ = "players"

    playerId = Column(Integer, primary_key=True, autoincrement=True)
    playerName = Column(String(50), nullable=False)
    teamName = Column(String(128), nullable=True, index=True)
    playerPhoto = Column(Text)
    playerRole = Column(String(50))
    videoUuids = Column(Text)
