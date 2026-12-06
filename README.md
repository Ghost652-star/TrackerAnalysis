# TrackerAnalysis — 软式曲棍球球员追踪与赛事分析系统

基于 FairMOT 多目标跟踪和检索增强生成（RAG）的软式曲棍球（Floorball）赛事分析平台。支持上传比赛视频，自动完成球员追踪、场地透视变换、角色识别、球队归属分析，并生成包含跑动距离、热力图、队形稳定性等数据的结构化分析报告。

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3 + Vben Admin + Vite 5 |
| 后端 | Python FastAPI + Uvicorn (端口 8001) |
| 数据库 | MySQL 8.0 (floorball) |
| MOT 模型 | FairMOT (PaddleDetection / JDE 算法) |
| 人脸识别 | ResNet50 (PyTorch) |
| 角色聚类 | KMeans (球衣颜色) |
| 报告生成 | 可配置的 AI 服务、图表解读和软式曲棍球知识库 |

## 项目结构

```
TrackerAnalysis/
├── floorball_backend/          # 后端
│   ├── main.py                 # FastAPI 入口，路由定义
│   ├── config.py               # 数据库/路径配置
│   ├── models/                 # SQLAlchemy ORM 模型
│   ├── crud/                   # 数据访问层
│   ├── services/               # 业务逻辑层
│   │   ├── video_processor.py  # 核心处理管线（边框→裁剪→MOT→分析→报告）
│   │   ├── task_manager.py     # 任务状态管理
│   │   ├── role_cluster.py     # KMeans 球衣颜色聚类
│   │   ├── face_recognition_db.py  # ResNet50 球员识别
│   │   └── annotation_manager.py   # 人机协同标注
│   ├── mot_model/              # PaddleDetection 多目标跟踪
│   │   ├── deploy/pptracking/  # 推理引擎 (FairMOT)
│   │   ├── output_inference/   # 模型权重
│   │   ├── parse_data.py       # 数据分析/报告
│   │   └── utils.py            # 分析报告填充
│   └── playerdatabase/         # 球员数据库 (JSON + 照片)
│
├── floorball_frontend/         # 前端
│   └── src/
│       ├── api/floorball/      # API 请求封装
│       ├── views/floorball/    # 业务页面
│       │   ├── parsevideo/     # 赛事洞察（首页）
│       │   ├── dataset/        # 数据中心
│       │   ├── match/          # 比赛管理
│       │   └── athletesData/   # 运动员详情
│       └── router/routes/modules/
│           ├── parsevideo.ts
│           ├── playersdataset.ts
│           └── player.ts
│
├── 接口文档.md                  # API 接口说明
└── 项目部署指南.md              # 部署与运行指南
```

## 快速启动

### 环境要求

- Python 3.8 ~ 3.10（PaddlePaddle 兼容）
- Node.js ≥ 18.12.0
- pnpm ≥ 9.0.2
- MySQL 5.7 / 8.0

### 1. 创建数据库

```sql
CREATE DATABASE IF NOT EXISTS floorball DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. 配置数据库连接

编辑 `floorball_backend/config.py`：

```python
MYSQL_USER = "root"
MYSQL_PASSWORD = "123456"
MYSQL_HOST = "localhost"
MYSQL_PORT = 3306
MYSQL_DATABASE = "floorball"
```

### 3. 安装后端依赖

```bash
cd floorball_backend
pip install fastapi uvicorn sqlalchemy pymysql python-multipart openai python-dotenv
pip install opencv-python-headless scikit-learn Pillow numpy
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install paddlepaddle
pip install paddledet
```

### 4. 启动后端

```bash
cd floorball_backend
python main.py
# → Uvicorn running on http://127.0.0.1:8001
```

### 5. 安装前端依赖 & 启动

```bash
cd floorball_frontend
pnpm install
pnpm dev
# → http://localhost:5173
```

## 核心功能

### 智能追踪模块
- 上传视频 → 标注场地边界 → FairMOT 多目标跟踪 → 轨迹数据
- 人机协同标注：支持手动修正追踪结果

### 智能分析模块
- 透视变换：倾斜画面 → 标准俯视图坐标
- 球员分析：跑动距离、热力图、速度/加速度、方向变化
- 角色识别：KMeans 球衣颜色聚类 + 位置分析
- 球队归属：自动分队
- AI 报告：生成球员、团队和裁判的结构化 Markdown 分析报告，并引用软式曲棍球知识库

### 数据管理
- MySQL 持久化存储所有任务、球员、轨迹数据
- 前端交互式数据浏览与分析

## 软式曲棍球报告与 RAG

报告结合比赛数据、可用的图表解读和[软式曲棍球知识库](floorball_backend/knowledge_base/README.md)。检索从报告上下文规划多条查询，用 BM25 检索术语，并在配置阿里云服务时融合向量召回结果。引用战术资料时会提示模型标注资料编号和来源。安装 `jieba` 可启用中文分词，缺少该依赖时使用二字词检索。

将根目录的 [.env.example](.env.example) 复制为 `.env`，按需填写以下配置。

| 配置 | 作用 |
| --- | --- |
| `ALIYUN_API_KEY`、`ALIYUN_BASE_URL` | 启用云端查询规划、向量检索和图表解读。无密钥时使用本地检索，报告生成仍需要已配置的 AI 服务。 |
| `RAG_ENABLED` | 默认 `1`。设为 `0` 可使用原有检索流程。 |
| `RAG_RERANK` | 默认 `0`。设为 `1` 可启用 DashScope 重排，失败时继续使用融合排序。 |
| `ALIYUN_RERANK_MODEL`、`ALIYUN_RERANK_BASE_URL` | 指定重排模型和服务主地址。 |

可在视频分析完成后按现有流程生成报告。报告和知识库采用软式曲棍球术语。现有视频标定仍使用原有坐标模板，实际场地距离应按视频的标定结果解读。

## API 接口

详见 [接口文档.md](接口文档.md)

## 部署

详见 [项目部署指南.md](项目部署指南.md)

## License

MIT
