import json
import os
from typing import List, Dict, Optional
from config import settings
from models.base import SessionLocal
from crud.player_crud import create_player, get_player, update_player, delete_player
from models.player import Player


class PlayerDataManager:
    def __init__(self, db_path: str = "playerdatabase/playerdatabase.json"):
        """
        初始化 PlayerDataManager。
        :param db_path: JSON 文件路径
        """
        self.db_path = os.path.join(settings.BASE_DIR, db_path)
        self.players, self.next_player_id = self._load_data()
        self.db = SessionLocal()

    def _load_data(self):
        """
        从 JSON 文件加载球员数据，并获取最新的球员 ID。
        :return: (球员数据列表, 最新球员 ID)
        """
        if os.path.exists(self.db_path):
            with open(self.db_path, "r", encoding="utf-8") as file:
                data = json.load(file)
                return data.get("players", []), data.get("next_player_id", 1)
        return [], 1  # 如果文件不存在，从 ID=1 开始

    def _save_data(self):
        """
        将球员数据和最新的球员 ID 保存到 JSON 文件。
        """
        with open(self.db_path, "w", encoding="utf-8") as file:
            json.dump({"players": self.players, "next_player_id": self.next_player_id}, file, indent=4)

    def add_player(self, player_name: str , player_image: str = "", player_role: str = "", video_uuids: List[str] = None):
        """
        添加新球员，自动分配唯一 ID。
        :param player_name: 球员名称
        :param player_image: 球员图片路径
        :param player_role: 球员角色
        :param video_uuids: 球员涉及的场次视频的 UUID 列表
        """
        if video_uuids is None:
            video_uuids = []

        new_player = create_player(self.db, player_name, player_image, player_role, video_uuids)


        player_id = new_player.playerId  # 获取当前 ID
        self.players.append({
            "playerId": player_id,
            "playerName": player_name,
            "playerPhoto": player_image,
            "playerRole": player_role,
            "videoUuids": video_uuids
        })

        self.next_player_id += 1  # 更新 ID 计数器
        self._save_data()

        return player_id

    def get_player(self, player_id: int) -> Optional[Dict]:
        """
        根据球员 ID 查找球员。
        :param player_id: 球员 ID
        :return: 球员数据字典，如果未找到则返回 None
        """
        player = get_player(self.db, player_id)
        if player:
            return {
                "playerId": player.playerId,
                "playerName": player.playerName,
                "playerPhoto": player.playerPhoto,
                "playerRole": player.playerRole,
                "videoUuids": player.videoUuids
            }


    def delete_player(self, player_id: int):
        """
        删除球员。
        :param player_id: 球员 ID
        """
        player = self.get_player(player_id)
        if not player:
            raise ValueError(f"Player with ID {player_id} not found.")

        self.players = [p for p in self.players if p["playerId"] != player_id]
        self._save_data()

        # sql
        deleted_player = delete_player(self.db, player_id)
        return deleted_player is not None

    def get_all_players(self) -> List[Dict]:
        """
        获取所有球员数据。
        :return: 球员数据列表
        """
        players = self.db.query(Player).all()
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

    def update_player(self, player_id: int, player_name: str = None, player_photo: str = None, player_role: str = None, video_uuids: List[str] = None):
        """
        更新球员信息。
        :param player_id: 球员 ID
        :param player_name: 新球员名称（可选）
        :param player_photo: 新球员图片路径（可选）
        :param player_role: 新球员角色（可选）
        :param video_uuids: 新视频 UUID 列表（可选）
        """
        player = self.get_player(player_id)
        if not player:
            raise ValueError(f"Player with ID {player_id} not found.")
        if player_name:
            player["playerName"] = player_name
        if player_photo:
            player["playerPhoto"] = player_photo
        if player_role:
            player["playerRole"] = player_role
        if video_uuids is not None:
            player["videoUuids"] = video_uuids
        self._save_data()

        # sql
        player = get_player(self.db, player_id)
        if not player:
            return None

        updated_player = update_player(
            self.db,
            player_id,
            player_name if player_name else player.playerName,
            player_photo if player_photo else player.playerPhoto,
            player_role if player_role else player.playerRole,
            video_uuids if video_uuids else player.videoUuids
        )
        return updated_player

player_data_manager = PlayerDataManager()  # 全局单例
