import json
import os
import cv2
from typing import List, Dict
from pathlib import Path
from config import settings
from models.base import SessionLocal
from crud.annotation_crud import create_annotation, get_annotation_from_key, update_annotation, delete_annotation
from crud.need_annotation_crud import get_need_annotation,complete_annotation

class AnnotationManager:
    """管理人工标注流程：
    - 提供需要标注的项（need_annotation）
    - 接收标注结果（upload_annotation），支持 keep_new / assign / ignore 三种操作
    - 将标注结果持久化到 MySQL annotations 表
    """
    def __init__(self, task_id: str):
        self.task_id = task_id
        self.data_dir = settings.result_path("data", self.task_id)
        self.imgs_dir = settings.result_path("imgs", self.task_id)

        # 创建路径
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
        Path(self.imgs_dir).mkdir(parents=True, exist_ok=True)

        # 文件路径
        self.need_annotation_file = os.path.join(self.data_dir, f"need_annotation.json")
        self.after_annotation_file = os.path.join(self.data_dir, f"after_annotation.json")

        # 初始化数据
        self._initialize_storage()

        # sql
        self.db = SessionLocal()

    def _initialize_storage(self):
        """如果 JSON 文件不存在，创建一个默认结构"""
        if not os.path.exists(self.need_annotation_file):
            data = {"total_annotations": 0, "current_key": 0, "annotations": {}}
            self._save_data(data, self.need_annotation_file)

        if not os.path.exists(self.after_annotation_file):
            data = {"annotations": {}}
            self._save_data(data, self.after_annotation_file)

    def _load_data(self, file_path: str) -> Dict:
        """加载 JSON 数据"""
        with open(file_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _save_data(self, data: Dict, file_path: str):
        """保存 JSON 数据"""
        with open(file_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

    # def add_annotation(self, frame_path: str, target_image_path: str, frame_id: int, track_id: int, tlwh: List[int]):
    #     """
    #     添加新的标注任务(暂时没有使用)
    #     """
    #     data = self._load_data(self.need_annotation_file)
    #     annotation_key = str(data["total_annotations"])  # 以索引作为键
    #     data["annotations"][annotation_key] = {
    #         "frame_path": frame_path,
    #         "target_image_path": target_image_path,
    #         "frame_id": frame_id,
    #         "track_id": track_id,
    #         "tlwh": tlwh,
    #         "status": "pending"  # 标记为待标注
    #     }
    #     data["total_annotations"] += 1
    #     self._save_data(data, self.need_annotation_file)

    def upload_annotation(self, key , result):
        """上传标注结果到数据库：
        - keep_new：保留该目标为新角色（后续需要关联球员数据库）
        - assign：将当前 track_id 与已有的 track_id 合并
        - ignore：忽略该目标（从轨迹中删除）
        """
        # 查找need_annotation表中的annotationId
        need_annotation = get_need_annotation(self.db, key)
        if need_annotation:
            # 查找是否已经存在标注结果
            annotation = get_annotation_from_key(self.db, need_annotation.annotationId)
            if annotation:
                # 更新标注结果
                update_annotation(self.db, annotation.annotationId, task_id=annotation.taskId, key=key, action=result["action"], assigned_track_id=result["assigned_track_id"], role=result["role"], frame_id=need_annotation.frameId, track_id=need_annotation.trackId, tlwh=annotation.tlwh, frame_path=need_annotation.framePath, target_image_path=need_annotation.targetImagePath)
                # 修改need_annotation表中的状态
                complete_annotation(self.db, need_annotation.annotationId)
                return True
            else:
                # 创建新的标注结果
                create_annotation(self.db, task_id=need_annotation.taskId, key=key, action=result["action"], assigned_track_id=result["assigned_track_id"], role=result["role"], frame_id=need_annotation.frameId, track_id=need_annotation.trackId, tlwh=need_annotation.tlwh, frame_path=need_annotation.framePath, target_image_path=need_annotation.targetImagePath)
                # 修改need_annotation表中的状态
                complete_annotation(self.db, need_annotation.annotationId)
                return True
        else:
            return False

    def add_annotation(self, task_id: str, key: str, action: str, assigned_track_id: int, role: str):
        """向数据库添加标注记录（非 keep_new 场景，直接使用已有角色）"""
        new_annotation = create_annotation(self.db, task_id, key, action, assigned_track_id, role)
        return new_annotation.annotationId

    def get_next_annotation(self) -> Dict:
        """
        获取当前需要标注的项
        """
        data = self._load_data(self.need_annotation_file)
        current_key = str(data["current_key"])

        if current_key in data["annotations"]:
            return {"key": current_key, **data["annotations"][current_key]}
        return {}


    def update_annotation(self, key: str, result: Dict):
        """
        更新标注结果
        """
        data = self._load_data(self.need_annotation_file)
        if key in data["annotations"]:
            data["annotations"][key]["status"] = "completed"
            data["annotations"][key]["result"] = result
            data["current_key"] += 1  # 移动到下一个标注任务
            self._save_data(data, self.need_annotation_file)

            # 将标注结果保存到 "after_annotation.json"
            after_data = self._load_data(self.after_annotation_file)
            after_data["annotations"][key] = data["annotations"][key]
            self._save_data(after_data, self.after_annotation_file)
            return True
        else:
            return False

    def get_all_annotations(self) -> Dict:
        """获取所有标注数据"""
        return self._load_data(self.need_annotation_file)
