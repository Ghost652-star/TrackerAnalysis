from typing import Set, Dict

import cv2
import os
from config import settings
import uuid

from crud.player_results_crud import sync_player_results_from_context
from services.task_manager import task_manager
import json
from mot_model.deploy.pptracking.python.mot_jde_infer import run_mot_jde_inference
from mot_model.parse_data import process_role_data, get_video_info, init
from models.annotation import Annotation
from models.task import Task
from models.base import SessionLocal




def process_video(task_id, video_path, coordinates, margin):
    """视频处理主流程（按顺序执行）：添加边框 → 透视变换 → 裁剪 → FairMOT 模型推理"""
    try:
        video_process_tools = process_video_tools(task_id, video_path, coordinates, margin)
        video_process_tools.add_border_to_video()
        print("边框添加完毕")
        video_process_tools.process_video()
        print("透视变换完毕")
        video_process_tools.crop_polygon()
        print("视频裁剪完毕")
        task_manager.update_progress(task_id, 0, 1, "processing")
        video_process_tools.tracing_model()
        print("模型运行完毕")
    except Exception as e:
        print(f"[ERROR] 视频处理失败 task={task_id}: {e}")
        import traceback
        traceback.print_exc()
        db = SessionLocal()
        try:
            from models.task import Task
            task = db.query(Task).filter(Task.taskId == task_id).first()
            if task:
                task.status = "failed"
                task.progress = 0
                db.commit()
        finally:
            db.close()
        task_manager.tasks[task_id]["status"] = "failed"
        task_manager.tasks[task_id]["progress"] = 0.0
        raise

def generate_report(task_id):
    video_process_tools = process_video_tools(task_id, '', '', 0)
    video_process_tools.generate_report()

def generate_report_db(task_id):
    """从数据库读取标注角色，重新生成分析报告（区别于 generate_report 使用 KMeans 预测的角色）"""
    try:
        video_process_tools = process_video_tools(task_id, '', '', 0)
        video_process_tools.generate_report_db()
    except Exception as e:
        print(f"[ERROR] 报告生成失败 task={task_id}: {e}")
        import traceback
        traceback.print_exc()
        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.taskId == task_id).first()
            if task:
                task.status = "report_failed"
                db.commit()
        finally:
            db.close()
        if task_id in task_manager.tasks:
            task_manager.tasks[task_id]["status"] = "report_failed"

def process_annotations(task_id: str):
    """
    处理标注完成后的数据：
    1. 读取 `after_annotation.json`，维护 track_id 映射表 (`assign_map`) 和 `ignored_tracks` 集合。
    2. 清理 `cropped_anno.txt`：
       - 删除 `ignored_tracks` 里的 track_id。
       - 替换 `assign_map` 里的 track_id。
    3. 生成 `cropped_anno_cleaned.txt`。
    """
    # 定义路径
    data_storage_path = settings.result_path("data", task_id)
    after_annotation_file = os.path.join(data_storage_path, "after_annotation.json")
    cropped_anno_file = os.path.join(data_storage_path, "cropped_anno.txt")
    cropped_anno_cleaned_file = os.path.join(data_storage_path, "cropped_anno_cleaned.txt")

    # # 检查文件是否存在
    if not os.path.exists(cropped_anno_file):
        raise FileNotFoundError(f"❌ {cropped_anno_file} not found.")
    # if not os.path.exists(after_annotation_file):
    #     raise FileNotFoundError(f"❌ {after_annotation_file} not found.")
    #
    # # 读取 `after_annotation.json`
    # with open(after_annotation_file, "r", encoding="utf-8") as f:
    #     after_annotation_data = json.load(f)
    #
    # # 初始化 track_id 处理规则
    # assign_map = {}  # 记录 track_id 需要映射到哪个 assigned_track_id
    # ignored_tracks = set()  # 记录需要忽略的 track_id
    #
    # # 遍历 `after_annotation.json` 里的 annotations
    # for key, annotation in after_annotation_data.get("annotations", {}).items():
    #     result = annotation.get("result", {})
    #     action = result.get("action")
    #     assigned_track_id = result.get("assigned_track_id")
    #     track_id = str(annotation.get("track_id"))
    #
    #     if action == "assign" and assigned_track_id is not None:
    #         assign_map[track_id] = str(assigned_track_id)  # 记录 track_id → assigned_track_id 映射
    #     elif action == "ignore":
    #         ignored_tracks.add(track_id)  # 记录需要忽略的 track_id

    # sql
    db = SessionLocal()
    # 读取task_id对应的annotation
    annotations = db.query(Annotation).filter(Annotation.taskId == task_id).all()
    # 初始化 track_id 处理规则
    assign_map: Dict[str, str] = {}  # 记录 track_id → assigned_track_id 映射
    ignored_tracks: Set[str] = set()  # 记录需要忽略的 track_id
    # 遍历annotations
    for annotation in annotations:
        action = annotation.action
        assigned_track_id = annotation.assignedTrackId
        track_id = str(annotation.trackId)  # 转换为字符串方便匹配

        if action == "assign" and assigned_track_id is not None:
            assign_map[track_id] = str(assigned_track_id)  # 记录 track_id → assigned_track_id 映射
        elif action == "ignore":
            ignored_tracks.add(track_id)  # 记录需要忽略的 track_id

    # 读取 `cropped_anno.txt`
    with open(cropped_anno_file, "r", encoding="utf-8") as f:
        cropped_anno_lines = f.readlines()

    cleaned_lines = []

    for line in cropped_anno_lines:
        parts = line.strip().split(",")
        frame_id, track_id = parts[0], parts[1]

        # 忽略掉需要删除的 track_id
        if track_id in ignored_tracks:
            continue

        # 进行 track_id 映射
        if track_id in assign_map:
            parts[1] = assign_map[track_id]  # 替换 track_id

        cleaned_lines.append(",".join(parts) + "\n")

    # 写入 `cropped_anno_cleaned.txt`
    with open(cropped_anno_cleaned_file, "w", encoding="utf-8") as f:
        f.writelines(cleaned_lines)

    print(f"[OK] Annotation processing complete for task {task_id}. Cleaned file generated.")




    return cropped_anno_cleaned_file

import sys
from PyQt5.QtWidgets import QApplication, QMainWindow, QMessageBox, QSlider, QLabel, QLineEdit, QVBoxLayout, QHBoxLayout
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtGui import QImage, QPolygon, QFont, QPainter, QPixmap, QColor, QPen
from PyQt5.QtCore import Qt, QTimer
import cv2
import numpy as np
import os
import random
from tqdm import tqdm
import pandas as pd
import matplotlib.pyplot as plt
import time


class process_video_tools():
    """视频处理管线工具类，封装完整的视频→分析报告流水线。

    处理流程：
    1. add_border_to_video — 在原始视频四周添加绿色边框（标注场地边界外扩区域）
    2. process_video — 根据用户标注的四个角点生成透视变换矩阵（倾斜画面→俯视图）
    3. crop_polygon — 按照多边形区域裁剪视频，只保留场地内部
    4. tracing_model — 调用 FairMOT 多目标跟踪模型，生成轨迹数据
    5. generate_report / generate_report_db — 生成结构化分析报告
    """
    def __init__(self, task_id, video_path, coordinates, margin):
        self.pixmap = None
        self.place_frame = []
        self.count = 0

        self.video_height = None
        self.video_width = None
        self.fps = None
        self.wrapMatrix = None
        if coordinates != '':
            data = json.loads(coordinates)

            # 提取坐标并保存到列表中（兼容 keyframes 嵌套格式）
            if isinstance(data, dict) and 'keyframes' in data:
                kf = data['keyframes'][0]
                self.points = [(p['x'], p['y']) for p in kf['points']]
            else:
                self.points = [(point["x"], point["y"]) for point in data]

            # 打印结果
            print("解析后的坐标列表：", self.points)

        self.video_path = settings.upload_path(f"{task_id}.mp4")

        self.task_id = task_id
        self.margin = margin
        self.cap = cv2.VideoCapture()

        # 初始化颜色映射，保证不同键值的点颜色相同
        self.color_map = {}
        self.id_to_role = {}

        self.videos_storage_path = settings.result_path("videos", task_id)
        if not os.path.exists(self.videos_storage_path):
            os.makedirs(self.videos_storage_path)

        self.data_storage_path = settings.result_path("data", task_id)
        if not os.path.exists(self.data_storage_path):
            os.makedirs(self.data_storage_path)

        self.report_storage_path = settings.result_path("reports", task_id)
        if not os.path.exists(self.report_storage_path):
            os.makedirs(self.report_storage_path)

        self.imgs_storage_path = settings.result_path("imgs", task_id)
        if not os.path.exists(self.imgs_storage_path):
            os.makedirs(self.imgs_storage_path)

        self.test_length = 200

    '''
    截取原视频，逐帧添加边框后保存为新的视频
    '''

    def add_border_to_video(self):
        self.open_video_file()
        border_width = self.margin
        # 获取视频的帧宽高和帧率，用于初始化 VideoWriter

        fps = self.cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        # 创建 VideoWriter 对象
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')

        out = cv2.VideoWriter(self.videos_storage_path + '/bordered_video.mp4', fourcc, fps,
                              (self.video_width, self.video_height))

        # 逐帧处理并保存
        def add_border(frame):
            return cv2.copyMakeBorder(
                frame, border_width, border_width, border_width, border_width,
                cv2.BORDER_CONSTANT, value=(0, 249, 26)
            )

        total_frames = min(total_frames, self.test_length)
        current_frame = 1

        for _ in tqdm(range(total_frames), desc="Adding borders to frames", unit="frame"):
            ret, frame = self.cap.read()
            if not ret:
                break
            task_manager.update_progress(self.task_id, current_frame, total_frames, "Adding borders to frames")
            current_frame += 1
            processed_frame = add_border(frame)
            out.write(processed_frame)
        # 释放资源
        self.cap.release()
        out.release()

        # 更新视频的宽高信息

        print('扩展后视频尺寸:', self.video_width, self.video_height)

    '''
    裁剪视频：使用多边形 mask 只保留场地内部区域，外部填充灰色背景
    '''

    def crop_polygon(self):
        output_video_path = f'{self.videos_storage_path}/cropped.mp4'

        # Open the input video file
        input_video_path = f'{self.videos_storage_path}/bordered_video.mp4'
        cap = cv2.VideoCapture(input_video_path)
        if not cap.isOpened():
            print("无法打开视频")

        # Get video properties
        frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)

        # Define the crop_frame function
        polygon = self.get_scaled_polygon()

        def crop_frame(frame):
            # Create a black mask
            mask = np.zeros((frame_height, frame_width), dtype=np.uint8)
            # Fill the polygon area with white
            cv2.fillPoly(mask, [polygon], 255)
            # Keep the content inside the mask
            cropped = cv2.bitwise_and(frame, frame, mask=mask)
            # Create a gray background
            gray_background = np.full_like(frame, 128)
            # Use the inverted mask to overlay the background
            inverted_mask = cv2.bitwise_not(mask)
            result = cv2.bitwise_and(gray_background, gray_background, mask=inverted_mask)
            # Add the cropped content back to the result
            result = cv2.add(result, cropped)
            return result

        # Create VideoWriter for the output video

        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(output_video_path, fourcc, fps, (frame_width, frame_height))

        # Process frames
        total_frames = min(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), self.test_length)
        current_frame = 1
        # Process frames with progress bar
        with tqdm(total=total_frames, desc="cropping", unit="frame") as pbar:
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                task_manager.update_progress(self.task_id, current_frame, total_frames, "cropping")
                current_frame += 1
                processed_frame = crop_frame(frame)
                out.write(processed_frame)
                pbar.update(1)  # 更新进度条

        # Release resources
        cap.release()
        out.release()

        # self.clear()

    '''
    根据用户选取的四个角点生成透视变换矩阵，将倾斜视角映射为标准俯视图
    '''

    def process_video(self):
        # 交换后两个点的位置
        self.points[2], self.points[3] = self.points[3], self.points[2]
        src_points = np.array(self.points, dtype=np.float32)
        dst_points = np.array(
            [[0, 0], [self.video_width, 0], [0, self.video_height], [self.video_width, self.video_height]],
            dtype=np.float32)
        matrix = cv2.getPerspectiveTransform(src_points, dst_points)
        self.wrapMatrix = matrix
        self.points[2], self.points[3] = self.points[3], self.points[2]

    '''
    打开视频文件并获取帧率、宽度、高度
    '''

    def open_video_file(self):

        self.cap.open(self.video_path)
        if not self.cap.isOpened():
            print("无法打开视频")
        self.fps = int(self.cap.get(cv2.CAP_PROP_FPS))
        frame_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) + 2 * self.margin
        frame_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)) + 2 * self.margin
        self.video_width = frame_width
        self.video_height = frame_height
        return True

    '''
    label上的坐标放缩到视频上的坐标（当前实现为 1:1 映射，保留扩展接口）
    '''

    def get_scaled_polygon(self):
        # frame_height, frame_width, _ = self.frames_in_memory[0].shape
        x_scale = self.video_width / self.video_width
        y_scale = self.video_height / self.video_height
        ret = np.array([(int(p[0] * x_scale), int(p[1] * y_scale)) for p in self.points])
        return ret

    def display_frame_with_points(self, frame_pixmap):
        """
        在指定的 QLabel 上显示图像，并在图像上绘制点。

        :param frame_pixmap: 当前帧的 QPixmap
        :param points: 点数据，格式为 [{'person': (1410, 407)}, {'car': (1420, 420)}]
        """
        points = self.data[self.count]

        target_width = self.video_width
        target_height = self.video_height
        frame_pixmap = frame_pixmap.scaled(target_width, target_height)
        # 使用 QPainter 在图像上绘制点
        painter = QPainter(frame_pixmap)
        font = QFont("Arial", 10)
        painter.setFont(font)  # 设置字体
        for point_dict in points:
            for key, coord in point_dict.items():
                # 如果是新键值，分配随机颜色
                if key not in self.color_map:
                    if 'Red' in self.id_to_role[key]:
                        if 'keeper' in self.id_to_role[key]:
                            self.color_map[key] = QColor(166, 30, 5)
                        else:
                            self.color_map[key] = QColor(255, 39, 0)
                    elif 'Blue' in self.id_to_role[key]:
                        if 'keeper' in self.id_to_role[key]:
                            self.color_map[key] = QColor(6, 30, 139)
                        else:
                            self.color_map[key] = QColor(5, 50, 255)
                    else:
                        self.color_map[key] = QColor(255, 147, 0)

                # 绘制点
                painter.setPen(QPen(self.color_map[key], 10))  # 设置点的颜色和大小
                painter.drawPoint(coord[0], coord[1])

                # 绘制键值文字
                painter.setPen(QPen(QColor("red"), 2))  # 设置文字颜色
                painter.drawText(coord[0] + 5, coord[1] - 5, key)

        painter.end()
        self.place_frame.append(frame_pixmap)

    def display_picture(self):
        while self.count <= self.frame_length:
            # 获取当前帧的图像
            pixmap = self.pixmap

            # 创建一个 QPainter 对象
            painter = QPainter(pixmap)

            # 设置字体、颜色等
            font = QFont("Arial", 12, QFont.Bold)
            painter.setFont(font)
            painter.setPen(QColor(255, 255, 255))  # 设置白色字体

            # 在图像的左上角绘制当前帧编号
            frame_number = f"帧 {self.count + 1}"
            painter.drawText(10, 20, frame_number)  # (10, 20) 为文字绘制的位置

            # 完成绘制
            painter.end()

            # 显示当前帧及其点坐标
            self.display_frame_with_points(pixmap)
            print(f"第{self.count + 1}帧的点坐标:{self.data[self.count]}")

            # 更新帧计数
            self.count += 1

    def read_txt_by_line(self, file_path):
        """读取模型输出的轨迹文件，将检测框中心点经透视变换映射到俯视图坐标，并按帧分组"""
        # 按行读取文件并按逗号分隔存储到列表
        result = []
        frame = []
        i = 1
        with open(file_path, 'r', encoding='utf-8') as file:
            with open(f'{self.data_storage_path}/wrapped_points.txt', 'w', encoding='utf-8') as file_txt:
                for line in file:
                    point = {}
                    # 移除多余的空白和换行符后按逗号分割
                    split_line = line.strip().split(',')
                    id = split_line[1]
                    role = split_line[-1]
                    self.id_to_role[id] = role
                    # 计算坐标
                    x1 = float(split_line[2])
                    y1 = float(split_line[3])
                    x2 = float(split_line[2]) + float(split_line[4])
                    y2 = float(split_line[3]) + float(split_line[5])
                    x = (x1 + x2) * 0.5
                    k = 0.30
                    y = k * y1 + (1 - k) * y2
                    original_point = np.array([x, y, 1.0])
                    changed_point = self.wrapMatrix.dot(original_point)
                    changed_point_x = changed_point[0] / changed_point[2]
                    changed_point_y = changed_point[1] / changed_point[2] - 450

                    # 当前为 1:1 映射，保留缩放接口便于后续适配不同分辨率的视频输出
                    scale_x = self.video_width / self.video_width
                    scale_y = self.video_height / self.video_height
                    scaled_x = int(changed_point_x * scale_x)
                    scaled_y = int(changed_point_y * scale_y)
                    line = f'{split_line[0]},{split_line[1]},{changed_point_x},{changed_point_y},{split_line[10]}'
                    file_txt.write(line + '\n')  # 写入行并换行
                    # 构建 point 字典
                    point[split_line[1]] = (scaled_x, scaled_y)
                    # 根据帧号存储
                    current_frame = int(split_line[0])
                    if current_frame == i:
                        frame.append(point)
                    else:
                        result.append(frame)  # 添加当前帧数据
                        frame = [point]  # 开始新帧
                        i = current_frame
        # 添加最后一帧
        result.append(frame)
        return result

    def pixmap_list_to_video(self):
        """
        将 QPixmap 列表保存为视频。

        :param pixmap_list: QPixmap 对象的列表
        :param output_path: 输出视频文件路径
        :param fps: 视频帧率
        """
        pixmap_list = self.place_frame
        fps = 30
        output_path = f"{self.videos_storage_path}/topview_point_video.mp4"
        if len(pixmap_list) == 0:
            print("Pixmap 列表为空，无法生成视频。")
            return
        # 获取帧的宽度和高度
        first_image = pixmap_list[0].toImage()
        width = first_image.width()
        height = first_image.height()
        bytes_per_line = first_image.bytesPerLine()
        # 定义视频写入器
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')  # 使用 MP4 编码
        out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

        for pixmap in tqdm(pixmap_list, desc='generating top view point video', unit='frame'):
            # 转换 QPixmap 为 NumPy 数组 (BGR 格式)
            image = pixmap.toImage()
            image = image.convertToFormat(QImage.Format_RGBA8888)  # 转换为标准 RGBA 格式
            ptr = image.bits()
            ptr.setsize(image.byteCount())
            bgr_image = cv2.cvtColor(
                np.array(ptr).reshape((height, width, 4)),
                cv2.COLOR_RGBA2BGR
            )
            # 写入帧到视频
            out.write(bgr_image)
        out.release()
        print(f"俯视图视频已保存到: {output_path}")

    def tracing_model(self):
        """
        调用 FairMOT 多目标跟踪模型进行推理，并读取结果文件。
        """

        print('starting inference...')

        run_mot_jde_inference(
            model_dir=settings.BASE_DIR+'mot_model/output_inference/fairmot_hrnetv2_w18_dlafpn_30e_576x320',
            video_file=f'{self.videos_storage_path}/cropped.mp4',
            device='CPU',
            threshold=0.001,
            save_mot_txts=True,
            output_dir=self.data_storage_path,
            if_mark=True,
            task_id = self.task_id
        )

        self.data = self.read_txt_by_line(f'{self.data_storage_path}/cropped_anno_filled.txt')

        task_manager.complete_task(self.task_id, self.report_storage_path)


    def generate_report(self):
        video_name = self.task_id
        data, video_info, field, output_dir = init(video_name_input=video_name, field_size=(40, 20), _video_path='')
        print('-' * 50)
        print('analysis start')
        startTime = time.time()
        print('referee')
        referee_context = process_role_data(data, role='Referee', video_info=video_info, field_img=field, output_dir=output_dir, task_manager=task_manager, task_id=self.task_id)
        print('player')
        player_context = process_role_data(data, role='Player', video_info=video_info, field_img=field, output_dir=output_dir, task_manager=task_manager, task_id=self.task_id)
        print('team')
        team_context = process_role_data(data, role='Team', video_info=video_info, field_img=field, output_dir=output_dir)
        task_manager.complete_task(self.task_id, self.report_storage_path)
        print('analysis end')
        print('time cost:', time.time() - startTime)
        print('-' * 50)

        print('referee context')
        print(referee_context)
        print('player context')
        print(player_context)
        print('team context')
        print(team_context)

        # add_player_results(self.task_id, player_context)

    def generate_report_db(self):
        video_name = self.task_id
        data, video_info, field, output_dir = init(video_name_input=video_name, field_size=(40, 20), _video_path='')
        print('------------------------analysis start------------------------')
        # 读取数据库中对应task_id的annotation
        db = SessionLocal()
        annotations = db.query(Annotation).filter(Annotation.taskId == self.task_id).all()
        # 遍历data,如果id和annotation的id相同，就把role赋值给data的role
        # 建立annotation的id和role的映射
        dict_id_role = {}
        for annotation in annotations:
            dict_id_role[str(annotation.trackId)] = annotation.role
        # 遍历data，如果id在映射中，就把role赋值给data的role
        data['id'] = data['id'].astype(str)  # 确保 id 为字符串类型
        data['role'] = data['id'].map(dict_id_role).fillna('-1')  # 使用 map 进行映射

        print('-' * 50)
        print('analysis start')
        startTime = time.time()
        print('player')
        player_context = process_role_data(data, role='Player', video_info=video_info, field_img=field,
                                           output_dir=output_dir, task_manager=task_manager, task_id=self.task_id)
        print('referee')
        referee_context = process_role_data(data, role='Referee', video_info=video_info, field_img=field,
                                            output_dir=output_dir, task_manager=task_manager, task_id=self.task_id)
        print('team')
        try:
            team_context = process_role_data(data, role='Team', video_info=video_info, field_img=field,
                                             output_dir=output_dir, task_manager=task_manager, task_id=self.task_id)
        except Exception as e:
            print(f"[WARN] Team report skipped: {e}")
            team_context = {}
        task_manager.complete_task(self.task_id, self.report_storage_path)
        print('analysis end')
        print('time cost:', time.time() - startTime)
        print('-' * 50)

        with open(f'{self.data_storage_path}/player_context.json', 'w', encoding='utf-8') as f:
            json.dump(player_context, f, ensure_ascii=False, indent=4)
        with open(f'{self.data_storage_path}/team_context.json', 'w', encoding='utf-8') as f:
            json.dump(team_context, f, ensure_ascii=False, indent=4)

        db = SessionLocal()
        try:
            synced = sync_player_results_from_context(db, self.task_id)
            print(f"[OK] Synced {synced} player_results records for task {self.task_id}")
        finally:
            db.close()