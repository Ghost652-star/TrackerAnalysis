import json

import cv2
import numpy as np
from sklearn.cluster import KMeans
from sqlalchemy.orm import Session

from crud.need_annotation_crud import get_annotations, update_predict_role
from crud.task_crud import get_task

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
def assign_teams(players):
    """只将场内目标按球衣颜色分为红队、蓝队。

    聚类标签本身没有语义，因此前端仍允许用户在人工校正阶段交换或修改归属。
    """
    clusters = sorted({player.cluster for player in players})
    if not clusters:
        return
    red_cluster = clusters[0]
    blue_cluster = clusters[1] if len(clusters) > 1 else clusters[0]
    for player in players:
        player.predict_role = "Red Player" if player.cluster == red_cluster else "Blue Player"

# 5. 主函数
def cluster_role_from_db(db: Session, task_id: str):
    """
    主流程：从数据库读取标注 → KMeans 球衣颜色聚类 → 红/蓝两队 → 回写数据库。
    场外人员直接标记为 ignore；系统不再生成裁判、守门员等地板球角色。
    """
    # 获取所有标注
    annotations = get_annotations(db, task_id)
    if not annotations:
        return

    # 从 DB 读取场地坐标，计算边界
    task = get_task(db, task_id)
    coordinates = json.loads(task['coordinates'])
    if isinstance(coordinates, dict) and 'keyframes' in coordinates:
        points = [(p['x'], p['y']) for p in coordinates['keyframes'][0]['points']]
    else:
        points = [(p['x'], p['y']) for p in coordinates]
    x_coords = [p[0] for p in points]
    y_coords = [p[1] for p in points]
    field_bounds = (min(x_coords), max(x_coords), min(y_coords), max(y_coords))

    players, ignore_roles = [], []
    x_min, x_max, y_min, y_max = field_bounds
    for annotation in annotations:
        x, y, w, h = annotation.tlwh
        center_x, center_y = x + w / 2, y + h / 2
        if center_x < x_min or center_x > x_max or center_y < y_min or center_y > y_max:
            annotation.predict_role = "ignore"
            ignore_roles.append(annotation)
        else:
            players.append(annotation)

    # 聚类球员
    players = cluster_players(players, n_clusters=2, n_colors=5)

    assign_teams(players)

    # 回写红/蓝队和忽略项。
    for player in players:
        if hasattr(player, "predict_role"):
            update_predict_role(db, player.annotationId, player.predict_role)
    for ignore_role in ignore_roles:
        if hasattr(ignore_role, "predict_role"):
            update_predict_role(db, ignore_role.annotationId, ignore_role.predict_role)

