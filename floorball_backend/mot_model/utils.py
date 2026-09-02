import os
import re

from mot_model.api_using import get_placeholder_suggestions

_MEDIA_SUFFIXES = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.mp4', '.avi', '.mov')


def _looks_like_media_path(value: str) -> bool:
    normalized = value.replace('\\', '/').lower()
    return normalized.endswith(_MEDIA_SUFFIXES) or '/results/' in normalized or '/uploads/' in normalized


def _normalize_report_paths(obj, report_dir: str):
    """Convert absolute media paths to paths relative to the report file."""
    if isinstance(obj, dict):
        return {key: _normalize_report_paths(value, report_dir) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_normalize_report_paths(item, report_dir) for item in obj]
    if not isinstance(obj, str) or obj in ('', '暂无') or obj.startswith(('http://', 'https://')):
        return obj
    if not _looks_like_media_path(obj):
        return obj

    normalized = os.path.normpath(obj)
    if os.path.exists(normalized):
        return os.path.relpath(normalized, report_dir).replace('\\', '/')
    return obj.replace('\\', '/')


def generate_report(template, output_path, content, supplemental_context=""):
    """
    根据模板生成报告
    :param template: 模板字符串
    :param output_path: 输出路径
    :param kwargs: 填充模板所需的关键字参数
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    report_dir = os.path.dirname(os.path.abspath(output_path))
    content = _normalize_report_paths(content, report_dir)
    if template == 'Player':
        # 先替换最前面的基本信息
        player_report = base_player_header_template + base_template
        original_content = content.copy()
        for key, value in content.items():
            placeholder = f"{{{{ {key} }}}}"
            player_report = player_report.replace(placeholder, str(value))
        content = {'team1': content['team1'], 'team2': content['team2']}
        for team, team_content in content.items():
            player_report += player_header.replace("{{ team_id }}", team[-1])
            temp_player_report = player_template
            last_id = 0
            for key, value in team_content.items():
                # 提取并删除key中的数字
                # 提取字符串中的所有数字
                id = re.findall(r'\d+', key)[0]
                if id != last_id:
                    player_report += temp_player_report
                    temp_player_report = player_template
                    placeholder = r"{{player_id}}"
                    player_report = player_report.replace(placeholder, str(id))
                    last_id = id
                # 删除字符串中的所有数字
                clean_key = re.sub(r'\d+', '', key)
                placeholder = f"{{{{ {clean_key} }}}}"
                player_report = player_report.replace(placeholder, str(value))
        player_report += player_conclusion
        for key, value in original_content.items():
            placeholder = f"{{{{ {key} }}}}"
            player_report = player_report.replace(placeholder, str(value))
        report_content = player_report
    elif template == 'Referee':
        report_content = base_ref_header_template + base_template + referee_template
        for key, value in content.items():
            placeholder = f"{{{{ {key} }}}}"
            report_content = report_content.replace(placeholder, str(value))
    elif template == 'Team':
        report_content = base_team_header_template + base_template + team_template
        for key, value in content.items():
            placeholder = f"{{{{ {key} }}}}"
            report_content = report_content.replace(placeholder, str(value))

    prompt_content = report_content
    if supplemental_context:
        prompt_content += "\n\n---\n\n" + supplemental_context
    placeholder_dict = get_placeholder_suggestions(prompt_content, template, report_dir)
    for key, value in placeholder_dict.items():
        placeholder = f"{{{{ {key} }}}}"
        report_content = report_content.replace(placeholder, str(value))
        report_content = report_content.replace(r'\n', r'<br>')
    # 写入文件
    with open(output_path, 'w', encoding='utf-8') as file:
        file.write(report_content)


# 模板内容
base_ref_header_template = """
# 🏅 裁判分析报告
"""
base_player_header_template = """
# 🏅 球员分析报告
"""
base_team_header_template = """
# 🏅 团队分析报告
"""
base_template = """
## 📂 视频文件基本信息

- **文件名称**：**{{ video_name }}**
- **视频地址**：[点击查看视频]({{ video_path }})
- **视频时长**：**{{ video_duration }}**
- **视频帧率**：**{{ video_fps }} FPS**
- **视频尺寸**：**{{ video_resolution }}**

---
## 📊 数据与分析
"""
referee_template = """

### 🎥 裁判1

![裁判1切片]({{ ref1_img }})

#### 1️⃣ 运动轨迹

![裁判1运动轨迹]({{ ref1_trajectory_img }})

#### 2️⃣ 位置分布热力图

![裁判1位置分布热力图]({{ ref1_heatmap_img }})

#### 3️⃣ 总移动距离

- **总移动距离**：**{{ ref1_total_distance }}** 米

#### 4️⃣ 视角盲区出现次数

- **盲区次数**：**{{ ref1_blind_spot_count }}** 次
- **描述**：裁判1的视角没有覆盖所有场员超过1秒的次数。

---

### 🎥 裁判2

![裁判2切片]({{ ref2_img }})

#### 1️⃣ 运动轨迹

![裁判2运动轨迹]({{ ref2_trajectory_img }})

#### 2️⃣ 位置分布热力图

![裁判2位置分布热力图]({{ ref2_heatmap_img }})

#### 3️⃣ 总移动距离

- **总移动距离**：**{{ ref2_total_distance }}** 米

#### 4️⃣ 视角盲区出现次数

- **盲区次数**：**{{ ref2_blind_spot_count }}** 次
- **描述**：裁判2的视角没有覆盖所有场员超过1秒的次数。

---

## 🧠 总体表现分析

### 🕵️‍♂️ 裁判1

#### 1️⃣ 盲区分析

- **盲区覆盖时间占比**：**{{ ref1_blind_spot_ratio }} %**
- **盲区持续时间峰值**：**{{ ref1_blind_spot_peak_duration }} 秒**

#### 2️⃣ 位置分布喜好

- **常驻区域范围**：**{{ ref1_favorite_zone }}**
- **密度最大点对**：**{{ ref1_max_density_point }}**
- **分布协方差**：**{{ ref1_cov }}**

---

### 🕵️‍♂️ 裁判2

#### 1️⃣ 盲区分析

- **盲区覆盖时间占比**：**{{ ref2_blind_spot_ratio }} %**
- **盲区持续时间峰值**：**{{ ref2_blind_spot_peak_duration }} 秒**

#### 2️⃣ 位置分布喜好

- **常驻区域范围**：**{{ ref2_favorite_zone }}**
- **密度最大点对**：**{{ ref2_max_density_point }}**
- **分布协方差**：**{{ ref2_cov }}**

---

### 📊 总体

#### 1️⃣ 双裁判盲区分析

- **盲区交叠时间占比**：**{{ dual_blind_spot_overlap_ratio }} %**

#### 2️⃣ 站位分析（是否始终处于对角包裹所有场员）

- **对角站位准确率**：**{{ diagonal_positioning_accuracy }} %**

---

## 🚀 改进建议

### 🏆 裁判1

{{ 裁判1改进建议 }}

---

### 🏆 裁判2

{{ 裁判2改进建议 }}
    """
player_header = """
### 🏟 队伍{{ team_id }}
"""
player_template = """

#### ⚽ 球员{{player_id}}

![球员{{player_id}}切片]({{ player_img }})

##### 1️⃣ 运动轨迹

![球员{{player_id}}运动轨迹]({{ player_trajectory_img }})

##### 2️⃣ 总移动距离

- **总移动距离**：**{{ player_total_distance }}** 米

##### 3️⃣ 热点区域

![球员{{player_id}}热点区域]({{ player_heatmap_img }})

##### 4️⃣ 转变方向的次数（消耗体力）

- **方向转变次数**：**{{ player_direction_changes }}** 次

##### 5️⃣ 速度与加速度随时间变化

![球员{{player_id}}速度与加速度曲线]({{ player_speed_acceleration_img }})

##### 6️⃣ 高强度跑动持续时间

- **高强度跑动时间**：**{{ player_high_intensity_time }}** 秒

##### 7️⃣ 转向相对全体转向的反应时间

- **转向相对反应时间**：**{{ player_relative_react_time }} **

--- 
"""
player_conclusion = """
### 📈 小结
- **队伍1总移动距离**：**{{ team1_total_distance }}** 米
- **队伍2总移动距离**：**{{ team2_total_distance }}** 米
- **比赛节奏总结**：{{ 比赛节奏总结 }}
- **球员特点总结**：{{ 球员特点总结 }}
"""

team_template = """
### 🏟 队伍1

#### 1️⃣ 球员阵型图及相对位置变化图

![队伍1初始阵型图]({{ team1_original_formation_img }})
*图1：队伍1的阵型图*

- **阵型稳定性**：**{{ team1_formation_stability }}%**
  - 评估标准：阵型保持一致的时间占比赛总时间的比例,阵型保持一致指队伍中三个人形成的三角没有出现变换。

---

#### 2️⃣ 球员在场上的空间利用情况

![队伍1位置热力图]({{ team1_heatmap_img }})
*图2：队伍1的相对位置变化图*

- **占据空间大小**：**{{ team1_occupied_area }} 平方米**
  - 评估标准：根据球员在场上的活动范围计算队伍的空间占用率。

---

#### 3️⃣ 总跑动距离、平均速度和阵型变化频率

- **总跑动距离**：**{{ team1_total_distance }}** 米
- **平均速度**：**{{ team1_avg_speed }}** 米/秒
- **阵型变化频率**：**{{ team1_formation_change_frequency }}** 次/分钟

---
### 🏟 队伍2

#### 1️⃣ 球员阵型图及相对位置变化图

![队伍1初始阵型图]({{ team2_original_formation_img }})
*图1：队伍1的阵型图*

- **阵型稳定性**：**{{ team2_formation_stability }}%**
  - 评估标准：阵型保持一致的时间占比赛总时间的比例,阵型保持一致指队伍中三个人形成的三角没有出现变换。

---

#### 2️⃣ 球员在场上的空间利用情况

![队伍1位置热力图]({{ team2_heatmap_img }})
*图2：队伍1的相对位置变化图*

- **占据空间大小**：**{{ team2_occupied_area }} 平方米**
  - 评估标准：根据球员在场上的活动范围计算队伍的空间占用率。

---

#### 3️⃣ 总跑动距离、平均速度和阵型变化频率

- **总跑动距离**：**{{ team2_total_distance }}** 米
- **平均速度**：**{{ team2_avg_speed }}** 米/秒
- **阵型变化频率**：**{{ team2_formation_change_frequency }}** 次/分钟

---

### 📈 小结

#### 🏃‍♂️ **队伍总体表现**

- **队伍1总跑动距离**：**{{ team1_total_distance }}** 米
- **队伍2总跑动距离**：**{{ team2_total_distance }}** 米
- **队伍1平均速度**：**{{ team1_avg_speed }}** 米/秒
- **队伍2平均速度**：**{{ team2_avg_speed }}** 米/秒

---

#### 🔄 **阵型变化与稳定性**

- **队伍1阵型稳定性**：**{{ team1_formation_stability }}%**
- **队伍2阵型稳定性**：**{{ team2_formation_stability }}%**

---

#### 🏃‍♂️ **空间利用效率**

- **队伍1占据空间大小**：**{{ team1_occupied_area }} 平方米**
- **队伍2占据空间大小**：**{{ team2_occupied_area }} 平方米**

---

#### ⏳ **攻防转换效率**

- **攻防转换次数**：**{{ de_of_cnt }}**
- **攻防转换频率**：**{{ de_of_freq }} **

---

### 🚀 改进建议

#### 🏆 队伍1

{{ 队伍1改进建议 }}

---

#### 🏆 队伍2

{{ 队伍2改进建议 }}

"""
