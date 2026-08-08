import json
from typing import Union, List

from sqlalchemy.orm import Session
from models.player import Player

# video_uuids是一个列表，里面存放了视频的uuid
def create_player(db: Session, player_name: str, player_photo: str, player_role: str, video_uuids: Union[str, List[str]]):
    """创建球员记录（video_uuids 支持列表自动转 JSON 字符串存储）"""
    if isinstance(video_uuids, list):  # 确保 videoUuids 是字符串
        video_uuids = json.dumps(video_uuids)  # 转换为 JSON 字符串
    db_player = Player(playerName=player_name, playerPhoto=player_photo, playerRole=player_role, videoUuids=video_uuids)
    db.add(db_player)
    db.commit()
    db.refresh(db_player)
    return db_player

def get_player(db: Session, player_id: int):
    """通过 playerId 查询球员"""
    return db.query(Player).filter(Player.playerId == player_id).first()


def update_player(db: Session, player_id: int, player_name: str, player_photo: str, player_role: str, video_uuids: Union[str, List[str]]):
    """更新球员信息"""
    if isinstance(video_uuids, list):  # 确保 videoUuids 是字符串
        video_uuids = json.dumps(video_uuids)  # 转换为 JSON 字符串
    db_player = db.query(Player).filter(Player.playerId == player_id).first()
    if db_player:
        db_player.playerName = player_name
        db_player.playerPhoto = player_photo
        db_player.playerRole = player_role
        db_player.videoUuids = video_uuids
        db.commit()
        db.refresh(db_player)
    return db_player

def delete_player(db: Session, player_id: int):
    """删除球员记录"""
    db_player = db.query(Player).filter(Player.playerId == player_id).first()
    if db_player:
        db.delete(db_player)
        db.commit()
    return db_player