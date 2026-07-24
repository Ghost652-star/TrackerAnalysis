import os


class Settings:
    """应用全局配置：数据库连接、API密钥、文件路径等"""
    current_file_path = os.path.abspath(__file__)
    current_dir = os.path.dirname(current_file_path)
    BASE_DIR = current_dir.replace("\\", "/") + "/"

    # 统一使用 floorball_backend 下的绝对路径
    UPLOAD_DIR = os.path.join(current_dir, "uploads")  # 上传视频存放目录
    RESULT_DIR = os.path.join(current_dir, "results")  # 分析结果（数据、图片、视频、报告）存放目录

    ALLOWED_VIDEO_TYPES = ["video/mp4", "video/avi"]

    # 数据库
    MYSQL_USER = "root"
    MYSQL_PASSWORD = "123456"
    MYSQL_HOST = "localhost"
    MYSQL_PORT = 3306
    MYSQL_DATABASE = "floorball"

    def upload_path(self, *parts: str) -> str:
        return os.path.join(self.UPLOAD_DIR, *parts)

    def result_path(self, *parts: str) -> str:
        return os.path.join(self.RESULT_DIR, *parts)

    # DeepSeek API（优先读环境变量）
    DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "sk-30ab1bdc0e4d40bbb3041a67bdb6007d")
    DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/beta")

    def ensure_dirs(self) -> None:
        os.makedirs(self.UPLOAD_DIR, exist_ok=True)
        os.makedirs(self.RESULT_DIR, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
