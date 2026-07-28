import json
import os
from typing import Dict
from pathlib import Path

from config import settings
from crud.annotation_crud import create_annotation, get_annotation_from_key, update_annotation
from crud.need_annotation_crud import complete_annotation, get_need_annotation


class AnnotationManager:
    """管理人工标注流程：
    - 接收标注结果（upload_annotation），支持 keep_new / assign / ignore 三种操作
    - 将标注结果持久化到 MySQL annotations 表
    """
    def __init__(self, task_id: str):
        self.task_id = task_id
        self.data_dir = settings.result_path("data", self.task_id)
        self.imgs_dir = settings.result_path("imgs", self.task_id)

        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
        Path(self.imgs_dir).mkdir(parents=True, exist_ok=True)

        self.need_annotation_file = os.path.join(self.data_dir, "need_annotation.json")
        self.after_annotation_file = os.path.join(self.data_dir, "after_annotation.json")

        self._initialize_storage()

    def _initialize_storage(self):
        """如果 JSON 文件不存在，创建一个默认结构（兼容旧版，后续可移除）"""
        for path, default_data in [
            (self.need_annotation_file, {"total_annotations": 0, "current_key": 0, "annotations": {}}),
            (self.after_annotation_file, {"annotations": {}}),
        ]:
            if not os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(default_data, f, indent=4)

    def upload_annotation(self, key, result):
        """上传标注结果到数据库"""
        from models.base import SessionLocal
        db = SessionLocal()
        try:
            need_annotation = get_need_annotation(db, key)
            if not need_annotation:
                return False

            annotation = get_annotation_from_key(db, need_annotation.annotationId)
            if annotation:
                update_annotation(db, annotation.annotationId, task_id=annotation.taskId, key=key,
                                  action=result["action"], assigned_track_id=result["assigned_track_id"],
                                  role=result["role"], frame_id=need_annotation.frameId,
                                  track_id=need_annotation.trackId, tlwh=annotation.tlwh,
                                  frame_path=need_annotation.framePath,
                                  target_image_path=need_annotation.targetImagePath)
            else:
                create_annotation(db, task_id=need_annotation.taskId, key=key, action=result["action"],
                                  assigned_track_id=result["assigned_track_id"], role=result["role"],
                                  frame_id=need_annotation.frameId, track_id=need_annotation.trackId,
                                  tlwh=need_annotation.tlwh, frame_path=need_annotation.framePath,
                                  target_image_path=need_annotation.targetImagePath)

            complete_annotation(db, need_annotation.annotationId)
            return True
        finally:
            db.close()

    def add_annotation(self, task_id: str, key: str, action: str, assigned_track_id: int, role: str):
        """向数据库添加标注记录"""
        from models.base import SessionLocal
        db = SessionLocal()
        try:
            new_annotation = create_annotation(db, task_id, key, action, assigned_track_id, role)
            return new_annotation.annotationId
        finally:
            db.close()

    def get_next_annotation(self) -> Dict:
        """获取当前需要标注的项（从 JSON，保留旧接口兼容）"""
        if not os.path.exists(self.need_annotation_file):
            return {}
        with open(self.need_annotation_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        current_key = str(data.get("current_key", 0))
        entry = data.get("annotations", {}).get(current_key)
        return {"key": current_key, **entry} if entry else {}

    def update_annotation(self, key: str, result: Dict):
        """更新 JSON 标注结果（保留旧接口兼容）"""
        if not os.path.exists(self.need_annotation_file):
            return False
        with open(self.need_annotation_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if key not in data.get("annotations", {}):
            return False

        data["annotations"][key]["status"] = "completed"
        data["annotations"][key]["result"] = result
        data["current_key"] += 1
        with open(self.need_annotation_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)

        after_data = {}
        if os.path.exists(self.after_annotation_file):
            with open(self.after_annotation_file, "r", encoding="utf-8") as f:
                after_data = json.load(f)
        after_data.setdefault("annotations", {})[key] = data["annotations"][key]
        with open(self.after_annotation_file, "w", encoding="utf-8") as f:
            json.dump(after_data, f, indent=4)
        return True

    def get_all_annotations(self) -> Dict:
        """获取所有标注数据（从 JSON）"""
        if not os.path.exists(self.need_annotation_file):
            return {}
        with open(self.need_annotation_file, "r", encoding="utf-8") as f:
            return json.load(f)