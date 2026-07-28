from typing import Dict, List, Optional

from config import settings
from crud.player_crud import create_player, delete_player, get_player, update_player
from models.base import SessionLocal
from models.player import Player


class PlayerDataManager:
    def __init__(self):
        """球员数据管理器 —— 仅依赖 MySQL（已移除冗余的 JSON 文件持久化）"""
        pass

    def add_player(self, player_name: str, player_image: str = "", player_role: str = "", video_uuids: List[str] = None):
        if video_uuids is None:
            video_uuids = []

        db = SessionLocal()
        try:
            new_player = create_player(db, player_name, player_image, player_role, video_uuids)
            return new_player.playerId
        finally:
            db.close()

    def get_player(self, player_id: int) -> Optional[Dict]:
        db = SessionLocal()
        try:
            player = get_player(db, player_id)
            if player:
                return {
                    "playerId": player.playerId,
                    "playerName": player.playerName,
                    "playerPhoto": player.playerPhoto,
                    "playerRole": player.playerRole,
                    "videoUuids": player.videoUuids
                }
            return None
        finally:
            db.close()

    def delete_player(self, player_id: int):
        db = SessionLocal()
        try:
            player = get_player(db, player_id)
            if not player:
                raise ValueError(f"Player with ID {player_id} not found.")
            deleted_player = delete_player(db, player_id)
            return deleted_player is not None
        finally:
            db.close()

    def get_all_players(self) -> List[Dict]:
        db = SessionLocal()
        try:
            players = db.query(Player).all()
            return [
                {
                    "playerId": player.playerId,
                    "playerName": player.playerName,
                    "playerPhoto": player.playerPhoto,
                    "playerRole": player.playerRole,
                    "videoUuids": player.videoUuids
                }
                for player in players
            ]
        finally:
            db.close()

    def update_player(self, player_id: int, player_name: str = None, player_photo: str = None,
                      player_role: str = None, video_uuids: List[str] = None):
        db = SessionLocal()
        try:
            player = get_player(db, player_id)
            if not player:
                return None

            updated_player = update_player(
                db,
                player_id,
                player_name if player_name else player.playerName,
                player_photo if player_photo else player.playerPhoto,
                player_role if player_role else player.playerRole,
                video_uuids if video_uuids else player.videoUuids
            )
            return updated_player
        finally:
            db.close()


player_data_manager = PlayerDataManager()  # 全局单例