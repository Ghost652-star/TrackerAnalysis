-- 篮球视频分析系统：当前 MySQL 表结构参考
-- 数据库名：floorball（历史名称，业务已为篮球分析）
-- 说明：图片、报告、热力图和轨迹图均保存于 floorball_backend/results/，本文件不定义 BLOB 图片字段。

CREATE TABLE IF NOT EXISTS players (
  playerId INT NOT NULL AUTO_INCREMENT,
  playerName VARCHAR(50) NOT NULL,
  teamName VARCHAR(128) NULL,
  playerPhoto TEXT NULL,
  playerRole VARCHAR(50) NULL,
  videoUuids TEXT NULL,
  PRIMARY KEY (playerId),
  KEY ix_players_teamName (teamName)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS matches (
  matchId INT NOT NULL AUTO_INCREMENT,
  matchDate DATE NULL,
  venue VARCHAR(255) NULL,
  teamAName VARCHAR(128) NOT NULL,
  teamBName VARCHAR(128) NOT NULL,
  teamAScore INT NOT NULL DEFAULT 0,
  teamBScore INT NOT NULL DEFAULT 0,
  createdAt VARCHAR(32) NOT NULL,
  PRIMARY KEY (matchId)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS match_team_stats (
  id INT NOT NULL AUTO_INCREMENT,
  matchId INT NOT NULL,
  teamName VARCHAR(128) NOT NULL,
  points INT NOT NULL DEFAULT 0,
  rebounds INT NOT NULL DEFAULT 0,
  assists INT NOT NULL DEFAULT 0,
  steals INT NOT NULL DEFAULT 0,
  blocks INT NOT NULL DEFAULT 0,
  turnovers INT NOT NULL DEFAULT 0,
  twoPtMade INT NOT NULL DEFAULT 0,
  twoPtAttempted INT NOT NULL DEFAULT 0,
  threePtMade INT NOT NULL DEFAULT 0,
  threePtAttempted INT NOT NULL DEFAULT 0,
  freeThrowMade INT NOT NULL DEFAULT 0,
  freeThrowAttempted INT NOT NULL DEFAULT 0,
  defensiveRebounds INT NOT NULL DEFAULT 0,
  offensiveRebounds INT NOT NULL DEFAULT 0,
  potentialAssists INT NOT NULL DEFAULT 0,
  trueShootingPct FLOAT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_match_team_stats_team (matchId, teamName),
  KEY ix_match_team_stats_matchId (matchId),
  CONSTRAINT fk_match_team_stats_match FOREIGN KEY (matchId) REFERENCES matches(matchId)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS match_player_stats (
  id INT NOT NULL AUTO_INCREMENT,
  matchId INT NOT NULL,
  playerId INT NULL,
  teamName VARCHAR(128) NOT NULL,
  jerseyNumber VARCHAR(24) NULL,
  playerName VARCHAR(128) NULL,
  nameNeedsReview INT NOT NULL DEFAULT 0,
  minutes FLOAT NULL,
  points INT NOT NULL DEFAULT 0,
  rebounds INT NOT NULL DEFAULT 0,
  assists INT NOT NULL DEFAULT 0,
  steals INT NOT NULL DEFAULT 0,
  blocks INT NOT NULL DEFAULT 0,
  twoPtMade INT NOT NULL DEFAULT 0,
  twoPtAttempted INT NOT NULL DEFAULT 0,
  threePtMade INT NOT NULL DEFAULT 0,
  threePtAttempted INT NOT NULL DEFAULT 0,
  freeThrowMade INT NOT NULL DEFAULT 0,
  freeThrowAttempted INT NOT NULL DEFAULT 0,
  defensiveRebounds INT NOT NULL DEFAULT 0,
  offensiveRebounds INT NOT NULL DEFAULT 0,
  potentialAssists INT NOT NULL DEFAULT 0,
  turnovers INT NOT NULL DEFAULT 0,
  usageRatePct FLOAT NULL,
  trueShootingPct FLOAT NULL,
  plusMinus INT NULL,
  efficiency INT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_match_player_stat (matchId, teamName, jerseyNumber, playerName),
  KEY ix_match_player_stats_matchId (matchId),
  KEY ix_match_player_stats_playerId (playerId),
  CONSTRAINT fk_match_player_stats_match FOREIGN KEY (matchId) REFERENCES matches(matchId),
  CONSTRAINT fk_match_player_stats_player FOREIGN KEY (playerId) REFERENCES players(playerId)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS tasks (
  taskId VARCHAR(100) NOT NULL,
  videoPath TEXT NOT NULL,
  status VARCHAR(50) NULL DEFAULT 'processing',
  progress INT NULL DEFAULT 0,
  currentFrame INT NULL DEFAULT 0,
  resultPath TEXT NULL,
  contestName VARCHAR(100) NULL,
  taskTime VARCHAR(100) NULL,
  margin INT NULL,
  cameraMode VARCHAR(32) NULL DEFAULT 'manual_keyframes',
  matchId INT NULL,
  period INT NULL,
  coordinates TEXT NULL,
  PRIMARY KEY (taskId)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS need_annotations (
  annotationId INT NOT NULL AUTO_INCREMENT,
  taskId VARCHAR(100) NOT NULL,
  frameId INT NOT NULL,
  trackId INT NOT NULL,
  tlwh JSON NOT NULL,
  predict_role VARCHAR(50) NULL,
  framePath TEXT NOT NULL,
  targetImagePath TEXT NOT NULL,
  status VARCHAR(50) NULL DEFAULT 'pending',
  PRIMARY KEY (annotationId)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS annotations (
  annotationId INT NOT NULL AUTO_INCREMENT,
  taskId VARCHAR(100) NOT NULL,
  `key` VARCHAR(50) NOT NULL,
  frameId INT NOT NULL,
  trackId INT NOT NULL,
  tlwh JSON NOT NULL,
  framePath TEXT NOT NULL,
  targetImagePath TEXT NOT NULL,
  action VARCHAR(50) NOT NULL,
  assignedTrackId INT NULL,
  role VARCHAR(50) NULL,
  PRIMARY KEY (annotationId),
  CONSTRAINT fk_annotations_task FOREIGN KEY (taskId) REFERENCES tasks(taskId)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS associations (
  id INT NOT NULL AUTO_INCREMENT,
  taskId VARCHAR(100) NOT NULL,
  trackId INT NOT NULL,
  playerId INT NULL,
  matchPlayerStatId INT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS player_results (
  id INT NOT NULL AUTO_INCREMENT,
  playerId INT NOT NULL,
  taskId VARCHAR(100) NOT NULL,
  trackPath TEXT NULL,
  totalMovement FLOAT NULL,
  changeDirectionTimes INT NULL,
  speedList TEXT NULL,
  accelerationList TEXT NULL,
  highIntensityRunningTime FLOAT NULL,
  heatMapPath TEXT NULL,
  turnTime FLOAT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
