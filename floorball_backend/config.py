import os


class Settings:
    current_file_path = os.path.abspath(__file__)
    current_dir = os.path.dirname(current_file_path)
    BASE_DIR = current_dir.replace("\\", "/") + "/"

    # 统一使用 floorball_backend 下的绝对路径
    UPLOAD_DIR = os.path.join(current_dir, "uploads")
    RESULT_DIR = os.path.join(current_dir, "results")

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

    # 阿里云 DashScope/MaaS API（用于视觉理解 + 向量检索 + LLM 报告生成）
    ALIYUN_API_KEY = os.environ.get(
        "ALIYUN_API_KEY",
        "sk-ws-H.EDMIELE.bNYS.MEQCIFMdnD3yJn469-X909foKvnrilQpXAGswXWWneRy5E_gAiB_zqerDpY0rZkxJsgKKfld6vbR3doMr0iM8D6hDhihuA",
    )
    ALIYUN_BASE_URL = os.environ.get(
        "ALIYUN_BASE_URL",
        "https://llm-8ngnsu0m8pw804xl.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
    )
    # 视觉语言模型（看热力图/轨迹图等，输出文字描述）
    ALIYUN_VL_MODEL = os.environ.get("ALIYUN_VL_MODEL", "qwen-vl-plus")
    # 文本 LLM（用于生成知识库检索词，要求快）
    ALIYUN_LLM_MODEL = os.environ.get("ALIYUN_LLM_MODEL", "qwen-plus")
    # 报告生成 LLM（用于最终报告分析，要求质量高，带思考模式）
    ALIYUN_REPORT_MODEL = os.environ.get("ALIYUN_REPORT_MODEL", "glm-5.2")
    # Embedding 模型名
    ALIYUN_EMBED_MODEL = os.environ.get("ALIYUN_EMBED_MODEL", "text-embedding-v3")

    def ensure_dirs(self) -> None:
        os.makedirs(self.UPLOAD_DIR, exist_ok=True)
        os.makedirs(self.RESULT_DIR, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
