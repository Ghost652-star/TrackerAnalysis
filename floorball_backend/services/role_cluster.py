import json

import cv2
import numpy as np
from sklearn.cluster import KMeans
import os
from collections import defaultdict
from sqlalchemy.orm import Session
from itertools import combinations
from crud.need_annotation_crud import get_annotations, update_predict_role
from models.base import SessionLocal
from PIL import Image
from collections import Counter
from crud.task_crud import get_task

def is_color_close(color1, color2, threshold=50):
    """
    判断两个颜色是否接近
    :param color1: 颜色1 (RGB)
    :param color2: 颜色2 (RGB)
    :param threshold: 相似度阈值
    :return: True 如果颜色接近，否则 False
    """
    distance = np.linalg.norm(np.array(color1) - np.array(color2))
    return distance < threshold

def get_most_common_color(image_path):
    """
    提取图片中出现最多的颜色
    :param image_path: 图片路径
    :return: 出现最多的颜色 (R, G, B)
    """
    # 打开图片并转换为 RGB 模式
    image = Image.open(image_path).convert("RGB")
    # 将图片转换为像素列表
    pixels = list(image.getdata())
    # 统计每种颜色的出现次数
    color_counter = Counter(pixels)
    # 找到出现次数最多的颜色
    most_common_color = color_counter.most_common(1)[0][0]
    # 计算出现次数最多的颜色的频率
    most_common_color_frequency = color_counter.most_common(1)[0][1]
    most_common_color_frequency = most_common_color_frequency / len(pixels)

    return most_common_color, most_common_color_frequency

# 1. 提取图像中心区域的主要颜色
def extract_center_dominant_colors(image_path, n_colors=5):
    """
    提取图像中心区域的主要颜色
    :param image_path: 图像路径
    :param n_colors: 提取的主要颜色数量（默认5个）
    :return: 主要颜色的RGB值（列表）
    """
    try:
        data = np.fromfile(image_path, dtype=np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        print(f"Warning: Unable to read image {image_path}. Skipping.")
        return None
    if image is None:
        print(f"Warning: Unable to read image {image_path}. Skipping.")
        return None
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)  # 转换为RGB格式

    # 获取图像尺寸
    height, width, _ = image.shape

    # 计算中心区域的大小（宽度和高度均为原始图像的一半）
    region_width = width // 2
    region_height = height // 2

    # 获取图像中心点
    center_x, center_y = width // 2, height // 2

    # 提取中心区域
    x1 = max(center_x - region_width // 2, 0)
    x2 = min(center_x + region_width // 2, width)
    y1 = max(center_y - region_height // 2, 0)
    y2 = min(center_y + region_height // 4, height)
    center_region = image[y1:y2, x1:x2]

    # 将中心区域展平为像素列表
    pixels = center_region.reshape(-1, 3)

    # 去除[124, 126, 123]颜色的像素
    # pixels = [pixel for pixel in pixels if not is_color_close(pixel, [124, 126, 123], threshold=10)]

    # 使用K-Means提取主要颜色
    kmeans = KMeans(n_clusters=n_colors, random_state=42)
    kmeans.fit(pixels)
    dominant_colors = kmeans.cluster_centers_.astype(int)  # 主要颜色的RGB值

    # 计算每个颜色的频率
    labels = kmeans.labels_
    color_counts = np.bincount(labels)
    sorted_indices = np.argsort(color_counts)[::-1]  # 按频率从高到低排序
    dominant_colors = dominant_colors[sorted_indices]

    # 计算主要颜色的平均值
    average_color = np.mean(dominant_colors, axis=0).astype(int)  # 计算平均值

    return average_color

# 2. 聚类球员
def cluster_players(players, n_clusters=3, n_colors=5):
    """
    对球员进行聚类
    :param players: 球员列表，每个球员包含图像路径
    :param image_dir: 图像文件夹路径
    :param n_clusters: 聚类数量（默认3类）
    :param n_colors: 每张图像提取的主要颜色数量（默认5个）
    :return: 聚类结果（字典，键为类别，值为球员列表）
    """
    # 提取所有球员的颜色特征
    features = []
    valid_players = []
    for player in players:
        image_path = player.targetImagePath
        dominant_colors = extract_center_dominant_colors(image_path, n_colors=n_colors)
        if dominant_colors is not None:
            # 将颜色特征展平为特征向量
            feature = dominant_colors.flatten()
            features.append(feature)
            valid_players.append(player)

    features = np.array(features)  # 转换为 NumPy 数组

    if len(valid_players) < 2:
        for p in valid_players:
            p.cluster = 0
        return valid_players

    actual_clusters = min(n_clusters, len(valid_players))

    # 使用 K-Means 聚类
    kmeans = KMeans(n_clusters=actual_clusters, random_state=42)
    clusters = kmeans.fit_predict(features)

    # 将聚类结果分配给球员
    for i, player in enumerate(valid_players):
        player.cluster = clusters[i]

    return valid_players

# 3. 提取守门员
def extract_goalkeepers(annotations):
    """
    通过位置分析提取守门员：
    - 移除场地范围外的角色（ignore）
    - 计算所有角色两两之间的 x 距离，选择 x 间距最大且 y 间距最小的一对作为守门员
    （守门员通常站位靠近球门，水平距离最大、垂直差距最小）
    """
    task_id = annotations[0].taskId
    # 连接数据库
    db = SessionLocal()
    task = get_task(db, task_id)
    coordinates = task['coordinates']
    data = json.loads(coordinates)
    # 兼容 keyframes 嵌套格式
    if isinstance(data, dict) and 'keyframes' in data:
        points = [(p['x'], p['y']) for p in data['keyframes'][0]['points']]
    else:
        points = [(p['x'], p['y']) for p in data]
    x_coords = [p[0] for p in points]
    y_coords = [p[1] for p in points]
    x_max = max(x_coords)
    x_min = min(x_coords)
    y_max = max(y_coords)
    y_min = min(y_coords)

    ignore_roles = []
    for annotation in annotations:
        tlwh = annotation.tlwh
        x, y, w, h = tlwh
        center_x = x + w / 2
        center_y = y + h / 2
        # 判断是否在coordinates_data的范围内
        if center_x < x_min or center_x > x_max or center_y < y_min or center_y > y_max:
            annotation.predict_role = "ignore"
            ignore_roles.append(annotation)
            continue

        # 主要颜色为绿色的设置为ignore
        # image_path = annotation.targetImagePath
        # dominant_colors, dominant_colors_fre= get_most_common_color(image_path)
        # if dominant_colors is not None and dominant_colors_fre > 0.5:
        #     if is_color_close(dominant_colors, [124, 126, 123], threshold=10):
        #         annotation.predict_role = "ignore"
        #         ignore_roles.append(annotation)

    annotations = [ann for ann in annotations if ann not in ignore_roles]  # 移除 ignore 角色

    goalkeepers = []
    players = annotations.copy()  # 复制一份作为球员列表

    # 计算所有角色之间的相对距离
    distances = []
    for (ann1, ann2) in combinations(annotations, 2):
        x1, y1, w1, h1 = ann1.tlwh
        x2, y2, w2, h2 = ann2.tlwh
        center_x1 = x1 + w1 / 2
        center_y1 = y1 + h1 / 2
        center_x2 = x2 + w2 / 2
        center_y2 = y2 + h2 / 2

        # 计算相对 x 距离和 y 距离
        dx = abs(center_x1 - center_x2)  # x 距离
        dy = abs(center_y1 - center_y2)  # y 距离
        distances.append((ann1, ann2, dx, dy))

    # 按照 x 距离从大到小排序，y 距离从小到大排序
    distances.sort(key=lambda x: (-x[2], x[3]))  # 先按 x 距离降序，再按 y 距离升序

    # 选择最合适的一对作为守门员
    if distances:
        best_pair = distances[0]  # 选择 x 距离最大且 y 距离最小的一对
        goalkeepers.extend([best_pair[0], best_pair[1]])  # 添加到守门员列表
        players.remove(best_pair[0])  # 从球员列表中移除
        players.remove(best_pair[1])  # 从球员列表中移除

    return goalkeepers, players, ignore_roles

# 4. 标记角色
def assign_roles(players, goalkeepers):
    """
    根据 KMeans 聚类结果分配角色名称：
    - 样本数最少的簇 → Referee（裁判人数通常最少）
    - 剩余两簇 → Red Player / Blue Player
    - 守门员根据其 x 坐标位置归属红/蓝方（基于场地左/右半区判断）
    """
    # 统计每个聚类的数量
    cluster_counts = {}
    for player in players:
        cluster = player.cluster
        if cluster not in cluster_counts:
            cluster_counts[cluster] = 0
        cluster_counts[cluster] += 1

    # 找到数量最少的聚类（Referee）
    referee_cluster = min(cluster_counts, key=cluster_counts.get)
    remaining = [c for c in cluster_counts if c != referee_cluster]
    if len(remaining) >= 2:
        redplayer_cluster = remaining[0]
        blueplayer_cluster = remaining[1]
    elif len(remaining) == 1:
        redplayer_cluster = remaining[0]
        blueplayer_cluster = remaining[0]
    else:
        redplayer_cluster = referee_cluster
        blueplayer_cluster = referee_cluster

    # 标记角色
    for player in players:
        if player.cluster == referee_cluster:
            player.predict_role = "Referee"
        elif player.cluster == redplayer_cluster:
            player.predict_role = "Red Player"
        elif player.cluster == blueplayer_cluster:
            player.predict_role = "Blue Player"

    # 标记守门员
    for goalkeeper in goalkeepers:
        x, y, w, h = goalkeeper.tlwh
        center_x = x + w / 2
        if center_x < 500:  # 根据实际情况调整阈值
            goalkeeper.predict_role = "Blue GoalKeeper"
        else:
            goalkeeper.predict_role = "Red GoalKeeper"

# 5. 主函数
def cluster_role_from_db(db: Session, task_id: str):
    """
    主流程：从数据库读取标注 → 提取守门员 → KMeans 球衣颜色聚类 → 分配角色 → 回写数据库

    聚类策略：基于目标图像中心区域的 HSV 主色进行 KMeans 聚类（n=3），
    分别对应 Red Player / Blue Player / Referee 三种角色。
    """
    # 获取所有任务
    annotations = get_annotations(db, task_id)

    # 提取守门员和球员
    goalkeepers, players, ignore_roles = extract_goalkeepers(annotations)

    # 聚类球员
    players = cluster_players(players, n_clusters=3, n_colors=5)

    # 标记角色
    assign_roles(players, goalkeepers)

    # 把players，goalkeepers，ignore_roles的predict_role写到annotations里
    for player in players:
        if hasattr(player, "predict_role"):
            update_predict_role(db, player.annotationId, player.predict_role)
    for goalkeeper in goalkeepers:
        if hasattr(goalkeeper, "predict_role"):
            update_predict_role(db, goalkeeper.annotationId, goalkeeper.predict_role)
    for ignore_role in ignore_roles:
        if hasattr(ignore_role, "predict_role"):
            update_predict_role(db, ignore_role.annotationId, ignore_role.predict_role)

    # # 保存结果到数据库
    # for annotation in annotations:
    #     if hasattr(annotation, "predict_role"):
    #         update_predict_role(db, annotation.annotationId, annotation.predict_role)

# 6. 测试代码
if __name__ == "__main__":
    db = SessionLocal()

    # 测试聚类和标记角色
    task_id = "task1"  # 替换为你的任务ID
    image_dir = settings.result_path("imgs", "people")
    cluster_role_from_db(db, task_id, image_dir)