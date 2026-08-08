import os
import json
from config import settings
from models.annotation import Annotation
from models.association import Association
from models.base import SessionLocal


def generate_need_association_database(task_id: str):
    """
    读取标注数据，提取 `action == "keep_new"` 的角色，存入 `need_association_database.json`。
    这些角色是新增的有效目标，后续需要与球员数据库中的 ID 关联。
    """
    data_storage_path = settings.result_path("data", task_id)
    need_association_file = os.path.join(data_storage_path, "need_association_database.json")

    db = SessionLocal()
    try:
        annotations = db.query(Annotation).filter(
            Annotation.taskId == task_id,
            Annotation.action == "keep_new"
        ).all()

        need_association_data = {
            "task_id": task_id,
            "unassigned_roles": []
        }
        for annotation in annotations:
            need_association_data["unassigned_roles"].append({
                "track_id": annotation.trackId,
                "frame_id": annotation.frameId,
                "tlwh": annotation.tlwh,
                "frame_path": annotation.framePath,
                "target_image_path": annotation.targetImagePath,
                "role": annotation.role
            })

        with open(need_association_file, "w", encoding="utf-8") as f:
            json.dump(need_association_data, f, indent=4)

        print(f"[INFO] 需要关联数据库的角色已保存: {need_association_file}")
        return need_association_data
    finally:
        db.close()

def process_association_and_update_txt(task_id: str):
    """
    读取数据库 `associations` 表，将 `track_id` 替换为 `player_id`，并更新标注文件。
    """
    data_storage_path = settings.result_path("data", task_id)
    updated_cropped_anno_file = os.path.join(data_storage_path, "cropped_anno_filled_associate.txt")


    # 连接数据库
    db = SessionLocal()

    # **Step 1: 获取 `track_id -> player_id` 关系**
    associations = db.query(Association).filter(Association.taskId == task_id).all()
    track_to_player_map = {str(a.trackId): str(a.playerId) for a in associations}

    # 读取 `cropped_anno_filled.txt`
    cropped_anno_filled_file = os.path.join(data_storage_path, "cropped_anno_filled.txt")
    with open(cropped_anno_filled_file, "r", encoding="utf-8") as f:
        cropped_anno_lines = f.readlines()

    # 对每一行进行处理
    updated_lines = []
    for line in cropped_anno_lines:
        parts = line.strip().split(",")
        track_id = parts[1]  # 获取 track_id

        # 如果 track_id 在关联数据库中，则映射到 player_id
        if track_id in track_to_player_map:
            player_id = track_to_player_map[track_id]

            # 替换 track_id 为 player_id
            updated_line = ",".join([parts[0], player_id] + parts[2:])
            updated_lines.append(updated_line + "\n")
        else:
            # 如果没有找到映射关系，在 track_id 前加上 "0"
            updated_line = ",".join([parts[0], "0" + track_id] + parts[2:])
            updated_lines.append(updated_line + "\n")

    # 保存更新后的 `cropped_anno_filled_updated.txt`
    with open(updated_cropped_anno_file, "w", encoding="utf-8") as f:
        f.writelines(updated_lines)

    print(f"[OK] 任务 {task_id} 的 `track_id` 已映射为 `player_id`，数据库已更新。")
    # 释放数据库连接
    db.close()
    return {"message": "Association processing completed successfully."}