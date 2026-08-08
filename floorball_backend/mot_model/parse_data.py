import json
import os
import time
from config import settings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import cv2
from matplotlib.colors import Normalize
import matplotlib.cm as cm
from scipy.stats import gaussian_kde
from sklearn.linear_model import LinearRegression
from mot_model.utils import generate_report
from tqdm  import tqdm
from config import settings
# 视频信息
def get_video_info(video_path):
    cap = cv2.VideoCapture(video_path)
    cap.open(video_path)
    info = {
        "fps": cap.get(cv2.CAP_PROP_FPS),
        "frame_count": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        "frame_width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "frame_height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        "duration": cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS),
    }
    cap.release()
    return info

# 声明全局变量
base_path = None
video_name = None
data_path = None
video_path = None
field_path = None
output_dir = None
video_with_border = None
field_width = None
field_height = None
video_info = None
cropped_video_info = None
x_to_real_scale = None
y_to_real_scale = None
data = None
field = None


def init(video_name_input='DHU黑咖vsFOX_1', field_size=(28, 15), base_dir=None, _video_path=None):
    global base_path, video_name, data_path, video_path, field_path, output_dir
    global video_with_border, field_width, field_height, video_info, cropped_video_info
    global x_to_real_scale, y_to_real_scale, data, field

    # 设置基础路径
    base_path = base_dir if base_dir else os.getcwd()

    # 设置动态参数
    video_name = video_name_input
    field_width, field_height = field_size

    # 配置路径
    data_path = settings.result_path("data", video_name, "wrapped_points.txt")
    video_path = settings.upload_path(f"{video_name}.mp4")
    field_path = os.path.join(settings.BASE_DIR, "field.jpg")
    output_dir = settings.result_path("imgs", video_name)
    video_with_border = settings.result_path("videos", video_name, "cropped.mp4")

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # 获取视频信息
    video_info = get_video_info(video_path)
    cropped_video_info = get_video_info(video_with_border)
    x_to_real_scale = field_width / cropped_video_info['frame_width']
    y_to_real_scale = field_height / cropped_video_info['frame_height']

    # 数据加载
    data = pd.read_csv(data_path, sep=',', header=None, names=['frame', 'id', 'x', 'y', 'role'])
    data['x_real'] = data['x'] * x_to_real_scale
    data['y_real'] = data['y'] * y_to_real_scale
    field = cv2.resize(plt.imread(field_path), (cropped_video_info['frame_width'], cropped_video_info['frame_height']))

    return data, video_info, field, output_dir



# 绘制运动轨迹
def draw_movement(data, entity_id, field_img, output_dir):
    """绘制运动轨迹并保存为图像"""
    entity_data = data[data['id'] == entity_id].iloc[::3]
    x, y, frames = entity_data['x'], entity_data['y'], entity_data['frame']
    cmap, norm = cm.viridis, Normalize(vmin=0, vmax=data['frame'].max())
    colors = cmap(norm(frames))

    plt.close('all')
    plt.figure(figsize=(32, 16))
    plt.imshow(field_img, interpolation='none')
    for i in range(len(x) - 1):
        plt.plot(x.iloc[i:i+2], y.iloc[i:i+2], color=colors[i], linewidth=4)
    plt.scatter(x, y, c=colors, s=50, edgecolor='black', zorder=5)
    plt.text(x.iloc[0], y.iloc[0], 'Start', fontsize=14, color='green', bbox=dict(facecolor='white', alpha=0.8))
    plt.text(x.iloc[-1], y.iloc[-1], 'End', fontsize=14, color='red', bbox=dict(facecolor='white', alpha=0.8))
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    ax = plt.gca()
    cbar = plt.colorbar(sm, ax=ax, orientation='horizontal', pad=0.05, fraction=0.05)
    cbar.ax.set_aspect(50)
    cbar.set_label('Frame Index', fontsize=14)
    # plt.colorbar(sm, ax=ax, orientation='horizontal').set_label('Frame Index', fontsize=14)
    plt.title(f'Entity {entity_id} Movement', fontsize=20)
    plt.savefig(f'{output_dir}/entity_{entity_id}_movement.png')
    # plt.show()
    plt.close()
    return f'{output_dir}/entity_{entity_id}_movement.png'

# 绘制热力图
def draw_heatmap(data, entity_id, field_img, grid_size=(50, 50), output_dir=None):
    """绘制热力图"""
    grid_height, grid_width = grid_size
    x_bins = np.linspace(0, field_width, grid_width + 1)
    y_bins = np.linspace(0, field_height, grid_height + 1)
    x, y = data[data['id'] == entity_id]['x_real'], data[data['id'] == entity_id]['y_real']
    heatmap, _, _ = np.histogram2d(y, x, bins=[y_bins, x_bins])
    heatmap /= np.sum(heatmap)
    plt.close('all')
    plt.figure(figsize=(16, 8))
    plt.imshow(field_img, extent=[0, field_width, field_height, 0])
    plt.imshow(heatmap, extent=[0, field_width, field_height, 0], cmap='hot', alpha=0.6)
    plt.colorbar().set_label('Normalized Density', fontsize=14)
    plt.title(f'Entity {entity_id} Heatmap', fontsize=20)
    if output_dir:
        plt.savefig(f'{output_dir}/entity_{entity_id}_heatmap.png')
    plt.close()
    # heatmap值大于阈值的横纵坐标范围
    # 随机生成一个对应维度的heatmap
    heatmap_random = np.random.rand(*heatmap.shape)
    y_index, x_index = np.where(heatmap_random > 0.0)
    y_index_max , y_index_min = np.max(y_index), np.min(y_index)
    x_index_max , x_index_min = np.max(x_index), np.min(x_index)
    heatmap_x_min, heatmap_x_max = x_bins[x_index_min], x_bins[x_index_max]
    heatmap_y_min, heatmap_y_max = y_bins[y_index_min], y_bins[y_index_max]
    return f'{output_dir}/entity_{entity_id}_heatmap.png', round(heatmap_x_min,2), round(heatmap_x_max,2), round(heatmap_y_min,2), round(heatmap_y_max,2)


def draw_team_heatmap(data, field_img, team_color, grid_size=(50, 50), output_dir=None):
    """绘制队伍热力图"""
    team_data = data[
        (data['role'].str.contains(team_color, case=False, na=False)) &
        (data['role'].str.contains('Player', case=False, na=False))
        ]
    grid_height, grid_width = grid_size
    x_bins = np.linspace(0, field_width, grid_width + 1)
    y_bins = np.linspace(0, field_height, grid_height + 1)
    sum_heatmap = np.zeros((grid_height, grid_width))
    for entity_id in team_data['id']:
        x, y = data[data['id'] == entity_id]['x_real'], data[data['id'] == entity_id]['y_real']
        heatmap, _, _ = np.histogram2d(y, x, bins=[y_bins, x_bins])
        sum_heatmap += heatmap
    sum_heatmap /= np.sum(sum_heatmap)
    plt.close('all')
    plt.figure(figsize=(16, 8))
    plt.imshow(field_img, extent=[0, field_width, field_height, 0])
    plt.imshow(sum_heatmap, extent=[0, field_width, field_height, 0], cmap='hot', alpha=0.6)
    plt.colorbar().set_label('Normalized Density', fontsize=14)
    plt.title(f'Team {team_color} Heatmap', fontsize=20)
    save_dir = f'{output_dir}/team_{team_color}_heatmap.png'
    if output_dir:
        plt.savefig(save_dir)
    # plt.show()
    plt.close()
    # heatmap值大于阈值的横纵坐标范围

    # y_index, x_index = np.where(sum_heatmap > 0.0)
    # y_index_max , y_index_min = np.max(y_index), np.min(y_index)
    # x_index_max , x_index_min = np.max(x_index), np.min(x_index)
    # heatmap_x_min, heatmap_x_max = x_bins[x_index_min], x_bins[x_index_max]
    # heatmap_y_min, heatmap_y_max = y_bins[y_index_min], y_bins[y_index_max]
    return save_dir, sum_heatmap


def analysis_heatmap(data,entity_id):
    # 注意，说是对heatmap的分析，其实其本质是对密度的分析，heatmap仅仅用于可视化才对。
    data = data[data['id'] == entity_id]
    x = data['x_real'].values
    y = data['y_real'].values

    if len(x) == 0:
        return 0.0, (0.0, 0.0)
    if len(x) == 1:
        return 0.0, (round(float(x[0]), 2), round(float(y[0]), 2))

    data = np.vstack([x, y])
    var_x = np.var(data[0], ddof=1)
    var_y = np.var(data[1], ddof=1)
    cov_xy = np.cov(data[0], data[1])[0, 1]

    try:
        kde = gaussian_kde(data)
    except np.linalg.LinAlgError:
        # 轨迹点共线或几乎不动时，KDE 协方差矩阵奇异，退化为均值位置
        return float(cov_xy), (round(float(np.mean(x)), 2), round(float(np.mean(y)), 2))

    x_grid = np.linspace(0, 28, 100)
    y_grid = np.linspace(0, 15, 100)
    x_grid, y_grid = np.meshgrid(x_grid, y_grid)
    grid_points = np.vstack([x_grid.ravel(), y_grid.ravel()])
    density = kde(grid_points)
    max_density_index = np.argmax(density)
    max_density_point = (round(x_grid.ravel()[max_density_index],2), round(y_grid.ravel()[max_density_index], 2))
    return cov_xy, max_density_point


def calculate_total_distance(data, entity_id):
    """
    计算指定 id 的人员的总移动距离。

    参数：
    - data: 包含轨迹数据的 DataFrame，需包含 'id', 'x', 'y' 列
    - id: 人员的唯一标识符

    返回：
    - float: 总移动距离
    """
    data = data[data['id'] == entity_id]
    x = data['x_real'].values
    y = data['y_real'].values
    distance = np.sqrt(np.diff(x) ** 2 + np.diff(y) ** 2)
    total_distance = np.sum(distance)
    return round(total_distance, 2)

# 计算盲区
def calculate_blind_areas(data, fps, frame_count, id):
    """计算盲区信息"""
    blind = np.zeros(frame_count, dtype=int)
    grouped = data.groupby('frame')
    for frame, group in grouped:
        if frame >= frame_count:
            break
        player_positions = group[('Goalkeeper' not in group['role']) and( group['role'] != 'Referee')][['x', 'y']]
        referee_positions = group[(group['role'] == 'Referee') & (group['id']==id)][['x', 'y']]
        if referee_positions.empty or player_positions.empty:
            continue
        for _, ref_pos in referee_positions.iterrows():
            x, y = ref_pos['x'], ref_pos['y']
            if (x > player_positions['x'].max() and y > player_positions['y'].max()) or (x < player_positions['x'].min() and y < player_positions['y'].min()):
                blind[frame] = 0
            else:
                blind[frame] = 1
    return blind

# 盲区分析
def analyze_blind_areas(blind, fps):
    """分析盲区出现次数和持续时间"""
    consecutive_blind = np.diff(np.pad(blind, (1, 1), constant_values=0))
    starts, ends = np.where(consecutive_blind == 1)[0], np.where(consecutive_blind == -1)[0]
    durations = ends - starts
    blind_duration = np.sum(blind) / fps
    blind_count = np.sum(durations >= fps)
    return blind_count, blind_duration, durations.max() / fps if len(durations) else 0

def analyze_unstable_time(unstable_seires, fps, duration):
    consecutive_unstable_seires = np.diff(np.pad(unstable_seires, (1, 1), constant_values=0))
    starts, ends = np.where(consecutive_unstable_seires == 1)[0], np.where(consecutive_unstable_seires == -1)[0]
    durations = ends - starts
    freq = np.sum(durations >= fps) / duration
    return freq

def total_blind_analysis(blinds, total_frames):
    if len(blinds) != 2:
        print(f'裁判人数（实际为{len(blinds)}）不为2！')
        return 0, 0

    arr1, arr2 = np.array(blinds[0]), np.array(blinds[1])

    # 盲区交叠占比
    bool_array = (arr1 == 1) & (arr2 == 1)
    count1 = np.sum(bool_array)  / total_frames

    # 占位准确率
    bool_array = (arr1 == 0) & (arr2 == 0)
    count2 = np.sum(bool_array) / total_frames

    return count1, count2

def interpolate_missing_frames(id_data, all_frames):
    """对每个id的数据进行插值填充"""
    id_data = id_data.set_index('frame').reindex(all_frames)
    id_data[['x', 'y']] = id_data[['x', 'y']].interpolate(method='linear', limit_direction='both')
    return id_data.reset_index()


def interpolate_missing_frames_dup(team_data, all_frames):
    result = []
    # 遍历每个 id 的数据
    for player_id, id_data in team_data.groupby('id'):
        # 确保按帧排序
        id_data = id_data.sort_values('frame')
        # 创建完整的帧索引
        id_data = id_data.set_index('frame').reindex(all_frames)
        # 补充 id 信息
        id_data['id'] = player_id
        # 插值数值列（role 等字符串列不能 interpolate）
        numeric_cols = id_data.select_dtypes(include=[np.number]).columns
        if len(numeric_cols) > 0:
            id_data[numeric_cols] = id_data[numeric_cols].interpolate(method='linear')
        id_data = id_data.ffill().bfill()
        # 重置索引
        id_data = id_data.reset_index()
        # 添加到结果列表
        result.append(id_data)
    # 合并所有玩家数据
    result_data = pd.concat(result, ignore_index=True)
    return result_data

def calculate_direction_change(data, k=5, threshold=60):
    def calculate_angle(vector1, vector2):
        """计算两个向量的夹角，返回角度"""
        norm1 = np.linalg.norm(vector1)
        norm2 = np.linalg.norm(vector2)
        # 检查向量是否为零向量
        if norm1 == 0 or norm2 == 0:
            return 0  # 如果有零向量，返回0度（无方向变化）
        cos_theta = np.dot(vector1, vector2) / (norm1 * norm2)
        return np.degrees(np.arccos(np.clip(cos_theta, -1.0, 1.0)))  # 限制cos值范围避免浮点误差

    # 获取所有帧编号和ID
    all_frames = sorted(data['frame'].unique())
    ids = data['id'].unique()

    # 用于存储每个id每一帧的向量
    vectors = {}
    for id in ids:
        id_data = data[data['id'] == id]
        if not id_data.empty:
            id_data = interpolate_missing_frames(id_data, all_frames)
            id_vectors = [
                (id_data.iloc[i + k][['x', 'y']].values - id_data.iloc[i][['x', 'y']].values)
                for i in range(k, len(id_data) - k, k)
            ]
            vectors[id] = id_vectors

    # 计算每个ID的方向变化，返回方向相同的ID数量
    frame_count = len(next(iter(vectors.values())))  # 假设插值后所有id帧数一致
    results = {id: [] for id in vectors}  # 用于存储每个ID在每一帧的方向数量
    for frame_idx in range(frame_count):
        for current_id, current_vectors in vectors.items():
            count = 0
            for other_id, other_vectors in vectors.items():
                if current_id != other_id:
                    angle = calculate_angle(current_vectors[frame_idx], other_vectors[frame_idx])
                    if angle < 30:  # 如果夹角小于30度，认为方向相同
                        count += 1
            results[current_id].append(count)
    try:
        # results[0]中值等于5的个数
        df_of_cnt = np.sum(np.array(results[current_id])==4)
        df_of_freq = df_of_cnt / len(results[current_id])
        # 计算每个ID的平均方向相同的ID数量
        average_counts = {id: round(np.mean(counts),4) for id, counts in results.items()}
    except:
        df_of_cnt = 0
        df_of_freq = 0
        average_counts = {id: round(np.mean(counts),4) for id, counts in results.items()}


    # 计算指定ID的方向变化次数，返回大于阈值的次数
    change_cnt = {}
    for id in ids:
        angles = []
        cnt = 0
        id_data = data[data['id'] == id].reset_index(drop=True)  # 选择第一个ID进行方向变化计算
        id_data = interpolate_missing_frames(id_data, all_frames)
        for i in range(k, len(id_data) - k, k):
            prev_point = id_data.iloc[i - k][['x', 'y']].values
            curr_point = id_data.iloc[i][['x', 'y']].values
            next_point = id_data.iloc[i + k][['x', 'y']].values
            # 计算前后两个向量
            vector1 = curr_point - prev_point
            vector2 = next_point - curr_point
            # 计算向量夹角
            angle = calculate_angle(vector1, vector2)
            angles.append(angle)
        # 计算方向变化次数，角度大于阈值的计数
        cnt = np.sum(np.array(angles) > threshold)
        change_cnt[id] = int(cnt)
    # 返回方向变化次数（cnt）和方向相同的ID数量的平均值（average_counts）
    return change_cnt, average_counts, df_of_cnt, df_of_freq

# 速度、加速度随时间变化图
def draw_speed_acceleration(data, entity_id, output_dir, fps, threshold=None):
    """绘制速度、加速度随时间变化图（使用场地米制坐标 x_real/y_real）"""
    entity_data = data[data['id'] == entity_id]
    if 'x_real' in entity_data.columns and 'y_real' in entity_data.columns:
        x, y = entity_data['x_real'], entity_data['y_real']
    else:
        x, y = entity_data['x'], entity_data['y']
    frames = entity_data['frame']
    x_diff, y_diff = np.diff(x), np.diff(y)
    speed = np.sqrt(x_diff ** 2 + y_diff ** 2) / fps

    if len(speed) < 2:
        # 数据点太少，无法计算加速度，返回空值
        return "", 0, [], []

    acceleration = np.diff(speed) / fps

    # 创建双坐标轴
    fig, ax1 = plt.subplots(figsize=(16, 8))

    # 绘制速度
    ax1.plot(frames.iloc[1:], speed, label='Speed', color='blue')
    if len(speed) > 0:
        ax1.scatter(frames.iloc[np.argmax(speed)], speed[np.argmax(speed)], color='green', s=100, label='Max Speed')
        ax1.scatter(frames.iloc[np.argmin(speed)], speed[np.argmin(speed)], color='black', s=100, label='Min Speed')
    ax1.set_xlabel('Frame Index', fontsize=14)
    ax1.set_ylabel('Speed', fontsize=14, color='blue')
    ax1.tick_params(axis='y', labelcolor='blue')

    # 创建共享 x 轴的右侧坐标轴
    ax2 = ax1.twinx()
    ax2.plot(frames.iloc[2:], acceleration, label='Acceleration', color='red')
    if len(acceleration) > 0:
        ax2.scatter(frames.iloc[np.argmax(acceleration) + 1], acceleration[np.argmax(acceleration)], color='red', s=100, label='Max Acceleration')
        ax2.scatter(frames.iloc[np.argmin(acceleration) + 1], acceleration[np.argmin(acceleration)], color='purple', s=100, label='Min Acceleration')
    ax2.set_ylabel('Acceleration', fontsize=14, color='red')
    ax2.tick_params(axis='y', labelcolor='red')

    # 设置图例和标题
    fig.legend(loc='upper right', fontsize=12)
    plt.title(f'Entity {entity_id} Speed and Acceleration', fontsize=20)
    plt.savefig(f'{output_dir}/entity_{entity_id}_speed_acceleration.png')
    plt.close()

    # 高强度跑动时间
    if threshold is None:
        threshold = np.quantile(speed, 0.75)
    high_intensity_time = np.sum(speed > threshold) / fps

    # 同时返回速度、加速度的列表
    return f'{output_dir}/entity_{entity_id}_speed_acceleration.png', round(high_intensity_time, 2), speed, acceleration


def draw_team_formation(data, output_dir, team_color, field_img, field_size=(28, 15)):
    """绘制队伍的阵型图"""
    field_width, field_height = field_size
    # 过滤队伍数据
    team_data = data[
        (data['role'].str.contains(team_color, case=False, na=False)) &
        (data['role'].str.contains('Player', case=False, na=False))
        ]
    team_data = interpolate_missing_frames_dup(team_data, all_frames = sorted(data['frame'].unique()))
    triangle_points = None
    for idx in range(1, len(team_data['frame'].unique()) + 1):
        temp_team_data = team_data[(team_data['frame'] == idx)]
        if temp_team_data.empty:
            print(f"No data found for team {team_color} in frame 1.")
            continue
        # 仅选择前三个点（若数据不足，直接返回）
        if len(temp_team_data) < 3:
            print(f"Not enough points (at least 3 required) for team {team_color} to form a triangle.")
            continue
        triangle_points = temp_team_data.iloc[:3]
        break

    if triangle_points is None:
        print(f"No data found for team {team_color} to form a triangle.")
        return ''
    else:
        # 绘制场地和队员
        plt.figure(figsize=(16, 8))
        plt.imshow(field_img)
        plt.scatter(
            triangle_points['x'],
            triangle_points['y'],
            c='red' if team_color.lower() == 'red' else 'blue',
            s=100,
            edgecolor='black',
            zorder=5
        )

        # 获取三角形点的坐标
        x_coords = triangle_points['x']
        y_coords = triangle_points['y']

        # 绘制连接线
        plt.plot(x_coords.tolist() + [x_coords.iloc[0]],
                 y_coords.tolist() + [y_coords.iloc[0]],
                 color ='red' if team_color.lower() == 'red' else 'blue',
                 linestyle='-',
                 linewidth=2,
                 zorder=6)
        # 填充三角形
        plt.fill(x_coords, y_coords, color='green', alpha=0.3, zorder=4)
        # 添加标题
        plt.title(f'Team {team_color} Formation', fontsize=20)
        # 保存图片
        output_path = os.path.join(output_dir, f'team_{team_color.lower()}_formation.png')
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        # plt.show()
        plt.close()
        print(f"Formation diagram with triangle saved to {output_path}")
        return output_path

def cal_formation_stability(data, team_color, threshold = 120):
    try:
        team_data = data[
            (data['role'].str.contains(team_color, case=False, na=False)) &
            (data['role'].str.contains('Player', case=False, na=False))
            ]
        team_data = interpolate_missing_frames_dup(team_data, all_frames = sorted(data['frame'].unique()))
        # 遍历每一帧，计算三角形所围成的三个角的角度，若角度大于阈值，则认为阵型不稳定，该帧记为1
        stability = np.zeros(data['frame'].max())
        for frame in range(1,data['frame'].max()):
            x_coords = team_data[team_data['frame'] == frame]['x']
            y_coords = team_data[team_data['frame'] == frame]['y']
            angles = []
            for i in range(3):
                p1 = np.array([x_coords.values[i], y_coords.values[i]])
                p2 = np.array([x_coords.values[(i + 1) % 3], y_coords.values[(i + 1) % 3]])
                p3 = np.array([x_coords.values[(i + 2) % 3], y_coords.values[(i + 2) % 3]])
                v1 = p1 - p2
                v2 = p3 - p2
                cos_theta = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2))
                angle = np.arccos(cos_theta)
                angles.append(np.degrees(angle))
            if any(angle > threshold for angle in angles):
                stability[frame] = 1
    except:
        stability = np.ones(data['frame'].max())
    return stability

def cal_total_distance(data, team_color):
    team_data = data[
        (data['role'].str.contains(team_color, case=False, na=False)) &
        (data['role'].str.contains('Player', case=False, na=False))
        ]
    total_distance = 0
    for player_id in team_data['id'].unique():
        total_distance += calculate_total_distance(team_data, player_id)
    return total_distance

def process_role_data(data, role, video_info, field_img, output_dir, field_size=(28, 15), task_manager=None, task_id=None):
    """
    根据角色类型处理数据，并调用相关函数完成分析和可视化。

    参数：
    - data: pd.DataFrame, 数据集。
    - role: str, 角色类型（'Referee', 'Player', 'Team'）。
    - video_info: dict, 包含视频的基本信息（如 fps, frame_count 等）。
    - field_img: ndarray, 场地图像。
    - output_dir: str, 输出图片保存的目录。
    - field_size: tuple, 场地大小（宽度, 高度）。
    """
    if role not in ['Referee', 'Player', 'Team']:
        raise ValueError("Invalid role. Please choose from 'Referee', 'Player', or 'Team'.")
    context = {
        "video_name": video_name,
        "video_path": video_path,
        "video_duration": f"{video_info['duration']:.2f}s",
        "video_fps": int(video_info["fps"]),
        "video_resolution": f"{video_info['frame_width']}x{video_info['frame_height']}",
    }
    if role == 'Team':
        for team_color in ['Red', 'Blue']:
            two_team_data = data[data['role'].str.contains('Player', case=False, na=False)]
            change_cnt, average_counts, df_of_cnt, df_of_freq = calculate_direction_change(two_team_data, k=15)
            team_original_formation_img = draw_team_formation(data,
                                                               output_dir, team_color=team_color,
                                                               field_img=field_img,
                                                               field_size=(video_info['frame_width'], video_info['frame_height']))
            stabilities = cal_formation_stability(data, team_color, threshold=120)
            freq = analyze_unstable_time(stabilities, video_info['fps'], video_info['duration']) # 帧每秒
            team_formation_stability_ratio = np.sum(stabilities) / video_info['frame_count']
            grid_size = (100, 50)
            team_heatmap_path, sum_heatmap = draw_team_heatmap(data, field_img, team_color, grid_size=grid_size, output_dir=output_dir)
            heatmap_radio = np.sum(sum_heatmap > 0.0) / (grid_size[0] * grid_size[1])
            team_total_distance = cal_total_distance(data, team_color)
            avg_speed = team_total_distance / video_info['duration']
            idx = 1 if team_color == 'Red' else 2
            context.update({
                f"team{idx}_original_formation_img": team_original_formation_img,
                f"team{idx}_formation_stability": round(1-team_formation_stability_ratio,2),
                f"team{idx}_heatmap_img": team_heatmap_path,
                f"team{idx}_occupied_area": round(15*28*heatmap_radio),
                f"team{idx}_total_distance": team_total_distance,
                f"team{idx}_avg_speed": round(avg_speed,2),
                f"team{idx}_formation_change_frequency": round(freq,2)*60,
                f"de_of_cnt": int(df_of_cnt),
                f"df_of_freq": round(df_of_freq,2)
            })
    else:
        # 提取对应角色的数据
        role_data = data[data['role'].str.contains(role, case=False, na=False)]
        if role_data.empty:
            print(f"No data found for role: {role}")
            return

        role_ids = role_data['id'].unique()
        field_width, field_height = field_size

        blinds = []
        idx = 1
        for idx, entity_id in tqdm(enumerate(role_ids), desc=f"Processing {role} data", total = len(role_ids)):
            entity_data = role_data[role_data['id'] == entity_id]
            if len(entity_data) < 3:
                print(f"Skipping {role} {entity_id}: only {len(entity_data)} tracking frames, too few for report")
                continue

            task_manager.update_progress(task_id=task_id, current_frame=idx, total_frames=len(role_ids), status=f"generating {role} report...")
            # 绘制运动轨迹
            movement_path = draw_movement(role_data, entity_id, field_img, output_dir)
            # 绘制热力图
            heatmap_path, x_min, x_max, y_min, y_max =  draw_heatmap(role_data, entity_id, field_img, grid_size=(100, 50), output_dir=output_dir)
            cov_xy, max_density_point = analysis_heatmap(role_data, entity_id)
            total_distance = calculate_total_distance(role_data, entity_id)
            prefix = 'ref' if role == 'Referee' else 'player'
            if role == 'Player':
                idx = entity_id
            elif role == 'Referee':
                idx = idx + 1
            context.update({
                f"{prefix}{idx}_trajectory_img": movement_path,
                f"{prefix}{idx}_heatmap_img": heatmap_path,
                f"{prefix}{idx}_total_distance": total_distance,
                f"{prefix}{idx}_favorite_zone": f"({x_min}, {y_min}) - ({x_max}, {y_max})",
                f"{prefix}{idx}_cov": round(cov_xy,2),
                f"{prefix}{idx}_max_density_point": max_density_point
            })
            # 如果是 Referee，则执行盲区计算
            if role == 'Referee':
                blind = calculate_blind_areas(data, video_info['fps'], video_info['frame_count'], id=entity_id)
                blinds.append(blind)
                blind_count, blind_duration, max_blind_duration = analyze_blind_areas(blind, video_info['fps'])
                context.update({
                    f"{prefix}{idx}_blind_spot_count": int(blind_count),
                    f"{prefix}{idx}_blind_spot_ratio": round(blind_count / video_info['frame_count'],4),
                    f"{prefix}{idx}_blind_spot_peak_duration": int(max_blind_duration)
                })
            elif role == 'Player':
                speed_curve_path, high_intensity_time, speed, acceleration = draw_speed_acceleration(role_data, entity_id, output_dir, video_info['fps'])
                context.update({
                    f"{prefix}{idx}_speed_acceleration_img": speed_curve_path,
                    f"{prefix}{idx}_high_intensity_time": high_intensity_time,
                    f"{prefix}{idx}_team": 1 if 'Red' in entity_data['role'].values[0] else 2,
                    f"{prefix}{idx}_speeds": speed,
                    f"{prefix}{idx}_acceleration": acceleration,
                })
        if role == 'Referee':
            dual_blind_spot_overlap_ratio,  diagonal_positioning_accuracy  = total_blind_analysis(blinds, video_info['frame_count'])
            context.update({
                "dual_blind_spot_overlap_ratio": round(dual_blind_spot_overlap_ratio,2),
                "diagonal_positioning_accuracy": round(diagonal_positioning_accuracy,2)
            })
        elif role == 'Player':
            change_cnt, average_counts, _, _ = calculate_direction_change(role_data, k=15)
            for key, value in change_cnt.items():
                context.update({
                    f"player{key}_direction_changes": value,
                })
            for key, value in average_counts.items():
                context.update({
                    f"player{key}_relative_react_time": value,
                })
            # context更新为一个字典，包含两个键，分别是team1和team2，值是一个字典，内容和上面的context一样
            team1 = {}
            team2 = {}
            team1_total_distance = 0
            team2_total_distance = 0
            for idx, entity_id in enumerate(role_ids):
                if f"player{entity_id}_trajectory_img" not in context:
                    continue
                team = 1 if 'Red' in role_data[role_data['id'] == entity_id]['role'].values[0] else 2
                if team == 1:
                    team1.update({
                        f"player{entity_id}_trajectory_img": context[f"player{entity_id}_trajectory_img"],
                        f"player{entity_id}_heatmap_img": context[f"player{entity_id}_heatmap_img"],
                        f"player{entity_id}_total_distance": context[f"player{entity_id}_total_distance"],
                        f"player{entity_id}_favorite_zone": context[f"player{entity_id}_favorite_zone"],
                        f"player{entity_id}_cov": context[f"player{entity_id}_cov"],
                        f"player{entity_id}_max_density_point": context[f"player{entity_id}_max_density_point"],
                        f"player{entity_id}_direction_changes": context[f"player{entity_id}_direction_changes"],
                        f"player{entity_id}_speed_acceleration_img": context[f"player{entity_id}_speed_acceleration_img"],
                        f"player{entity_id}_high_intensity_time": context[f"player{entity_id}_high_intensity_time"],
                        f"player{entity_id}_relative_react_time": context[f"player{entity_id}_relative_react_time"],
                        f"player{entity_id}_speeds": json.dumps(context[f"player{entity_id}_speeds"].tolist()),
                        f"player{entity_id}_acceleration": json.dumps(context[f"player{entity_id}_acceleration"].tolist()),
                    })
                    team1_total_distance += context[f"player{entity_id}_total_distance"]
                else:
                    team2.update({
                        f"player{entity_id}_trajectory_img": context[f"player{entity_id}_trajectory_img"],
                        f"player{entity_id}_heatmap_img": context[f"player{entity_id}_heatmap_img"],
                        f"player{entity_id}_total_distance": context[f"player{entity_id}_total_distance"],
                        f"player{entity_id}_favorite_zone": context[f"player{entity_id}_favorite_zone"],
                        f"player{entity_id}_cov": context[f"player{entity_id}_cov"],
                        f"player{entity_id}_max_density_point": context[f"player{entity_id}_max_density_point"],
                        f"player{entity_id}_direction_changes": context[f"player{entity_id}_direction_changes"],
                        f"player{entity_id}_speed_acceleration_img": context[f"player{entity_id}_speed_acceleration_img"],
                        f"player{entity_id}_high_intensity_time": context[f"player{entity_id}_high_intensity_time"],
                        f"player{entity_id}_relative_react_time": context[f"player{entity_id}_relative_react_time"],
                        f"player{entity_id}_speeds": json.dumps(context[f"player{entity_id}_speeds"].tolist()),
                        f"player{entity_id}_acceleration": json.dumps(context[f"player{entity_id}_acceleration"].tolist()),
                    })
                    team2_total_distance += context[f"player{entity_id}_total_distance"]
            context = {
                "video_name": video_name,
                "video_path": video_path,
                "video_duration": f"{video_info['duration']:.2f}s",
                "video_fps": int(video_info["fps"]),
                "video_resolution": f"{video_info['frame_width']}x{video_info['frame_height']}",
            }
            context.update({
                "team1": team1,
                "team2": team2,
                "team1_total_distance": round(team1_total_distance,2),
                "team2_total_distance": round(team2_total_distance,2)
            })
    generate_report(role, settings.result_path("reports", video_name, f"{role}.md"), context)
    print(f"Report saved at {settings.result_path('reports', video_name, f'{role}.md')}")
    return context

if __name__ == '__main__':
    print('analysis start')
    print('referee')
    startTime = time.time()
    process_role_data(data, role='Referee', video_info=video_info, field_img=field, output_dir=output_dir)
    print('player')
    process_role_data(data, role='Player', video_info=video_info, field_img=field, output_dir=output_dir)
    print('team')
    process_role_data(data, role='Team', video_info=video_info, field_img=field, output_dir=output_dir)
    print('analysis end')
    print('time cost:', time.time()-startTime)
