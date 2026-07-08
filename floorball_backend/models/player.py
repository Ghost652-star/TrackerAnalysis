from sqlalchemy import Column, Integer, String, Text
from .base import Base

class Player(Base):
    __tablename__ = "players"

    playerId = Column(Integer, primary_key=True, autoincrement=True)
    playerName = Column(String(50), nullable=False)
    playerPhoto = Column(Text)
    playerRole = Column(String(50))
    videoUuids = Column(Text)