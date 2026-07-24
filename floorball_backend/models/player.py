from sqlalchemy import Column, Integer, String, Text
from .base import Base

class Player(Base):
    """球员信息表 — 保存球员姓名、照片、角色和参赛记录"""
    __tablename__ = "players"

    playerId = Column(Integer, primary_key=True, autoincrement=True)
    playerName = Column(String(50), nullable=False)
    playerPhoto = Column(Text)
    playerRole = Column(String(50))
    videoUuids = Column(Text)