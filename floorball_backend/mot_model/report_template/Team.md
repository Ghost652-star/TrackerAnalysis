# 🏅 团队分析报告


## 📂 视频文件基本信息

- **文件名称**：**{{ video_name }}**
- **视频地址**：[点击查看视频]({{ video_path }})
- **视频时长**：**{{ video_duration }}**
- **视频帧率**：**{{ video_fps }} FPS**
- **视频尺寸**：**{{ video_resolution }}**

---

## 📊 数据与分析

### 🏟 队伍1

#### 1️⃣ 球员阵型图及相对位置变化图

![队伍1阵型图]({{ team1_formation_img }})
*图1：队伍1的阵型图*

![队伍1位置变化图]({{ team1_position_change_img }})
*图2：队伍1的相对位置变化图*

- **阵型稳定性**：**{{ team1_formation_stability }}%**
  - 评估标准：阵型保持一致的时间占比赛总时间的比例,阵型保持一致指队伍中三个人形成的三角没有出现变换。

---

#### 2️⃣ 球员在场上的空间利用情况

![队伍1空间利用图]({{ team1_space_usage_img }})
*图3：队伍1球员在场上的空间利用情况*

- **占据空间大小**：**{{ team1_occupied_area }} 平方米**
  - 评估标准：根据球员在场上的活动范围计算队伍的空间占用率。

---

#### 3️⃣ 总跑动距离、平均速度和阵型变化频率

- **总跑动距离**：**{{ team1_total_distance }}** 米
- **平均速度**：**{{ team1_avg_speed }}** 米/秒
- **阵型变化频率**：**{{ team1_formation_change_frequency }}** 次/分钟

---

#### 4️⃣ 攻防转换效率

![队伍1攻防转换图]({{ team1_transition_img }})
*图4：队伍1的攻防转换效率图*

- **从防守到进攻的过渡时间**：**{{ team1_defense_to_offense_time }}** 秒
- **从进攻到防守的过渡时间**：**{{ team1_offense_to_defense_time }}** 秒
  - 评估标准：两种转换的时间均衡性和速度。

---

### 🏟 队伍2

#### 1️⃣ 球员阵型图及相对位置变化图

![队伍2阵型图]({{ team2_formation_img }})
*图1：队伍2的阵型图*

![队伍2位置变化图]({{ team2_position_change_img }})
*图2：队伍2的相对位置变化图*

- **阵型稳定性**：**{{ team2_formation_stability }}%**
  - 评估标准：阵型保持一致的时间占比赛总时间的比例,阵型保持一致指队伍中三个人形成的三角没有出现变换。

---

#### 2️⃣ 球员在场上的空间利用情况

![队伍2空间利用图]({{ team2_space_usage_img }})
*图3：队伍2球员在场上的空间利用情况*

- **占据空间大小**：**{{ team2_occupied_area }} 平方米**
  - 评估标准：根据球员在场上的活动范围计算队伍的空间占用率。

---

#### 3️⃣ 总跑动距离、平均速度和阵型变化频率

- **总跑动距离**：**{{ team2_total_distance }}** 米
- **平均速度**：**{{ team2_avg_speed }}** 米/秒
- **阵型变化频率**：**{{ team2_formation_change_frequency }}** 次/分钟

---

#### 4️⃣ 攻防转换效率

![队伍2攻防转换图]({{ team2_transition_img }})
*图4：队伍2的攻防转换效率图*

- **从防守到进攻的过渡时间**：**{{ team2_defense_to_offense_time }}** 秒
- **从进攻到防守的过渡时间**：**{{ team2_offense_to_defense_time }}** 秒
  - 评估标准：两种转换的时间均衡性和速度。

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

- **队伍1防守到进攻的过渡时间**：**{{ team1_defense_to_offense_time }}** 秒
- **队伍2防守到进攻的过渡时间**：**{{ team2_defense_to_offense_time }}** 秒

---

### 🚀 改进建议

#### 🏆 队伍1

{{ team1_suggestion }}

---

#### 🏆 队伍2

{{ team2_suggestion }}

