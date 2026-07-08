from sqlalchemy.orm import Session
from models.player_results import player_results
from typing import List, Optional

# **1. 创建运动员比赛数据**
def create_player_result(db: Session, player_id: int, task_id: str, track_path: str,
                         total_movement: float, change_direction_times: int, speed_list: str,
                         acceleration_list: str, high_intensity_running_time: float,
                         heat_map_path: str, turn_time: float = 0.0):
    new_result = player_results(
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
def get_player_result(db: Session, player_id: int, task_id: str) -> Optional[player_results]:
    return db.query(player_results).filter(
        player_results.playerId == player_id,
        player_results.taskId == task_id
    ).first()

# **3. 查询所有运动员的比赛数据**
def get_all_player_results(db: Session) -> List[player_results]:
    return db.query(player_results).all()

# 查询某个运动员的所有比赛数据
def get_player_all_results(db: Session, player_id: int) -> List[player_results]:
    return db.query(player_results).filter(
        player_results.playerId == player_id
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

# **5. 删除运动员比赛数据**
def delete_player_result(db: Session, player_id: int, task_id: str):
    result = get_player_result(db, player_id, task_id)
    if result:
        db.delete(result)
        db.commit()
    return result
