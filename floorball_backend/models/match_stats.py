"""一场篮球比赛及其官方技术统计的持久化模型。"""

from sqlalchemy import Column, Date, Float, ForeignKey, Integer, String, UniqueConstraint

from models.base import Base


class Match(Base):
    __tablename__ = "matches"

    matchId = Column(Integer, primary_key=True, autoincrement=True)
    matchDate = Column(Date, nullable=True)
    venue = Column(String(255), nullable=True)
    teamAName = Column(String(128), nullable=False)
    teamBName = Column(String(128), nullable=False)
    teamAScore = Column(Integer, nullable=False, default=0)
    teamBScore = Column(Integer, nullable=False, default=0)
    createdAt = Column(String(32), nullable=False)


class MatchTeamStat(Base):
    __tablename__ = "match_team_stats"
    __table_args__ = (UniqueConstraint("matchId", "teamName", name="uq_match_team_stats_team"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    matchId = Column(Integer, ForeignKey("matches.matchId"), nullable=False, index=True)
    teamName = Column(String(128), nullable=False)
    points = Column(Integer, nullable=False, default=0)
    rebounds = Column(Integer, nullable=False, default=0)
    assists = Column(Integer, nullable=False, default=0)
    steals = Column(Integer, nullable=False, default=0)
    blocks = Column(Integer, nullable=False, default=0)
    turnovers = Column(Integer, nullable=False, default=0)
    twoPtMade = Column(Integer, nullable=False, default=0)
    twoPtAttempted = Column(Integer, nullable=False, default=0)
    threePtMade = Column(Integer, nullable=False, default=0)
    threePtAttempted = Column(Integer, nullable=False, default=0)
    freeThrowMade = Column(Integer, nullable=False, default=0)
    freeThrowAttempted = Column(Integer, nullable=False, default=0)
    defensiveRebounds = Column(Integer, nullable=False, default=0)
    offensiveRebounds = Column(Integer, nullable=False, default=0)
    potentialAssists = Column(Integer, nullable=False, default=0)
    trueShootingPct = Column(Float, nullable=True)


class MatchPlayerStat(Base):
    __tablename__ = "match_player_stats"
    __table_args__ = (
        UniqueConstraint("matchId", "teamName", "jerseyNumber", "playerName", name="uq_match_player_stat"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    matchId = Column(Integer, ForeignKey("matches.matchId"), nullable=False, index=True)
    playerId = Column(Integer, ForeignKey("players.playerId"), nullable=True, index=True)
    teamName = Column(String(128), nullable=False)
    jerseyNumber = Column(String(24), nullable=True)
    playerName = Column(String(128), nullable=True)
    nameNeedsReview = Column(Integer, nullable=False, default=0)
    minutes = Column(Float, nullable=True)
    points = Column(Integer, nullable=False, default=0)
    rebounds = Column(Integer, nullable=False, default=0)
    assists = Column(Integer, nullable=False, default=0)
    steals = Column(Integer, nullable=False, default=0)
    blocks = Column(Integer, nullable=False, default=0)
    twoPtMade = Column(Integer, nullable=False, default=0)
    twoPtAttempted = Column(Integer, nullable=False, default=0)
    threePtMade = Column(Integer, nullable=False, default=0)
    threePtAttempted = Column(Integer, nullable=False, default=0)
    freeThrowMade = Column(Integer, nullable=False, default=0)
    freeThrowAttempted = Column(Integer, nullable=False, default=0)
    defensiveRebounds = Column(Integer, nullable=False, default=0)
    offensiveRebounds = Column(Integer, nullable=False, default=0)
    potentialAssists = Column(Integer, nullable=False, default=0)
    turnovers = Column(Integer, nullable=False, default=0)
    usageRatePct = Column(Float, nullable=True)
    trueShootingPct = Column(Float, nullable=True)
    plusMinus = Column(Integer, nullable=True)
    efficiency = Column(Integer, nullable=True)
