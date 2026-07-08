from sqlalchemy import Column, Integer, JSON, Text, ForeignKey, String
from models.base import Base

class Association(Base):
    __tablename__ = "associations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    taskId = Column(String(100), nullable=False)
    trackId = Column(Integer, nullable=False)
    playerId = Column(Integer, nullable=False)
