import json
import os

from sqlalchemy.orm import Session

from config import settings
from models.association import Association
from models.player_results import PlayerResults
from typing import List, Optional

# **1. 创建运动员比赛数据**
def create_player_result(db: Session, player_id: int, task_id: str, track_path: str,
                         total_movement: float, change_direction_times: int, speed_list: str,
                         acceleration_list: str, high_intensity_running_time: float,
                         heat_map_path: str, turn_time: float = 0.0):
    """创建单场比赛的球员分析结果记录"""
    new_result = PlayerResults(
        playerId=player_id,
        taskId=task_id,
        trackPath=track_path,
        totalMovement=total_movement,
        changeDirectionTimes=change_direction_times,
        speedList=speed_list,
        accelerationList=acceleration_list,
        highIntensityRunningTime=high_intensity_running_time,
        heatMapPath=heat_map_path,
        turnTime=turn_time
    )
    db.add(new_result)
    db.commit()
    db.refresh(new_result)
    return new_result

# **2. 查询某个运动员在某个任务中的比赛数据**
def get_player_result(db: Session, player_id: int, task_id: str) -> Optional[PlayerResults]:
    return db.query(PlayerResults).filter(
        PlayerResults.playerId == player_id,
        PlayerResults.taskId == task_id
    ).first()

# **3. 查询所有运动员的比赛数据**
def get_all_player_results(db: Session) -> List[PlayerResults]:
    return db.query(PlayerResults).all()

# 查询某个运动员的所有比赛数据
def get_player_all_results(db: Session, player_id: int) -> List[PlayerResults]:
    return db.query(PlayerResults).filter(
        PlayerResults.playerId == player_id
    ).all()

# **4. 更新运动员比赛数据**
def update_player_result(db: Session, player_id: int, task_id: str, updates: dict):
    result = get_player_result(db, player_id, task_id)
    if not result:
        return None

    for key, value in updates.items():
        if hasattr(result, key):
            setattr(result, key, value)

    db.commit()
    db.refresh(result)
    return result

def sync_player_results_from_context(db: Session, task_id: str) -> int:
    """将 player_context.json 中的指标与图片路径写入 PlayerResults（依赖 associations 表）。"""
    context_path = settings.result_path("data", task_id, "player_context.json")
    if not os.path.exists(context_path):
        return 0

    with open(context_path, "r", encoding="utf-8") as file:
        player_context = json.load(file)

    players_data = {}
    players_data.update(player_context.get("team1", {}))
    players_data.update(player_context.get("team2", {}))

    associations = db.query(Association).filter(Association.taskId == task_id).all()
    synced = 0
    for assoc in associations:
        # 单场技术统计可直接关联 track，不要求也不伪造旧球员库的 playerId。
        if assoc.playerId is None:
            continue
        prefix = f"player{assoc.trackId}"
        payload = {
            "trackPath": players_data.get(f"{prefix}_trajectory_img"),
            "heatMapPath": players_data.get(f"{prefix}_heatmap_img"),
            "totalMovement": players_data.get(f"{prefix}_total_distance"),
            "changeDirectionTimes": players_data.get(f"{prefix}_direction_changes"),
            "speedList": players_data.get(f"{prefix}_speeds"),
            "accelerationList": players_data.get(f"{prefix}_acceleration"),
            "highIntensityRunningTime": players_data.get(f"{prefix}_high_intensity_time"),
            "turnTime": players_data.get(f"{prefix}_relative_react_time") or 0.0,
        }

        existing = get_player_result(db, assoc.playerId, task_id)
        if existing:
            update_player_result(db, assoc.playerId, task_id, payload)
        else:
            create_player_result(
                db=db,
                player_id=assoc.playerId,
                task_id=task_id,
                track_path=payload["trackPath"],
                total_movement=payload["totalMovement"],
                change_direction_times=payload["changeDirectionTimes"],
                speed_list=payload["speedList"],
                acceleration_list=payload["accelerationList"],
                high_intensity_running_time=payload["highIntensityRunningTime"],
                heat_map_path=payload["heatMapPath"],
                turn_time=payload["turnTime"],
            )
        synced += 1
    return synced


# **5. 删除运动员比赛数据**
def delete_player_result(db: Session, player_id: int, task_id: str):
    result = get_player_result(db, player_id, task_id)
    if result:
        db.delete(result)
        db.commit()
    return result
