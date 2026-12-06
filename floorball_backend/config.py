import os

from dotenv import load_dotenv, set_key

# 项目根目录的 .env（config.py 位于 floorball_backend/ 下，向上取一层）
_ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
load_dotenv(_ENV_FILE)


class Settings:
    """应用全局配置：数据库连接、API密钥、文件路径等"""
    current_file_path = os.path.abspath(__file__)
    current_dir = os.path.dirname(current_file_path)
    BASE_DIR = current_dir.replace("\\", "/") + "/"

    # 统一使用 floorball_backend 下的绝对路径
    UPLOAD_DIR = os.path.join(current_dir, "uploads")  # 上传视频存放目录
    RESULT_DIR = os.path.join(current_dir, "results")  # 分析结果（数据、图片、视频、报告）存放目录
    CAMERA_PROFILE_DIR = os.path.join(current_dir, "camera_profiles")  # 相机内参/畸变配置

    ALLOWED_VIDEO_TYPES = ["video/mp4", "video/avi"]

    # 视频分析默认处理完整比赛。设置为正整数时可用于开发/排障时限制处理帧数。
    # 例如：MAX_VIDEO_FRAMES=300；0（默认）表示不限制。
    MAX_VIDEO_FRAMES = int(os.environ.get("MAX_VIDEO_FRAMES", "0"))

    # 数据库
    MYSQL_USER = "root"
    MYSQL_PASSWORD = "123456"
    MYSQL_HOST = "localhost"
    MYSQL_PORT = 3306
    MYSQL_DATABASE = "floorball"

    # 报告检索增强，关闭后沿用原有向量或关键词检索。
    RAG_ENABLED = os.environ.get("RAG_ENABLED", "1") == "1"
    RAG_RERANK = os.environ.get("RAG_RERANK", "0") == "1"
    ALIYUN_RERANK_MODEL = os.environ.get("ALIYUN_RERANK_MODEL", "gte-rerank-v2")
    ALIYUN_RERANK_BASE_URL = os.environ.get("ALIYUN_RERANK_BASE_URL", "")

    # --- AI Provider 配置 ---
    # 内置默认列表（从环境变量读取 fallback）
    AI_PROVIDERS = [
        {
            "name": "deepseek",
            "api_key": os.environ.get("DEEPSEEK_API_KEY", ""),
            "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/beta"),
            "model": "deepseek-chat",
        },
    ]

    # 运行时状态
    _runtime_providers: dict[str, dict] = {}  # name -> config (覆盖或自定义)
    _active_provider: str = "deepseek"

    def _is_builtin(self, name: str) -> bool:
        return any(p["name"] == name for p in self.AI_PROVIDERS)

    def _merge_provider(self, name: str) -> dict | None:
        """合并默认配置与运行时覆盖，或返回自定义 provider"""
        defaults = next((p for p in self.AI_PROVIDERS if p["name"] == name), None)
        override = self._runtime_providers.get(name, {})

        if defaults is None:
            # 自定义 provider — 必须完整存在于运行时
            return override if override.get("name") else None

        merged = dict(defaults)
        merged.update(override)
        return merged

    def get_providers(self) -> list[dict]:
        """返回所有 provider（脱敏），供前端展示"""
        result = []
        # 内置 provider
        for p in self.AI_PROVIDERS:
            merged = self._merge_provider(p["name"])
            if merged:
                result.append({
                    "name": merged["name"],
                    "has_api_key": bool(merged["api_key"]),
                    "base_url": merged["base_url"],
                    "model": merged["model"],
                    "builtin": True,
                })
        # 自定义 provider（运行时添加，不在内置列表中）
        for name, cfg in self._runtime_providers.items():
            if not self._is_builtin(name):
                result.append({
                    "name": cfg.get("name", name),
                    "has_api_key": bool(cfg.get("api_key", "")),
                    "base_url": cfg.get("base_url", ""),
                    "model": cfg.get("model", ""),
                    "builtin": False,
                })
        return result

    def get_provider(self, name: str) -> dict | None:
        """返回指定 provider 的完整配置（含真实 api_key）"""
        return self._merge_provider(name)

    def get_active_provider(self) -> dict:
        """返回当前激活的 provider 完整配置"""
        return self._merge_provider(self._active_provider) or {}

    def update_providers(self, providers: list[dict], active: str) -> None:
        """从 API 写入运行时 provider 配置"""
        for p in providers:
            name = p.get("name")
            if not name:
                continue

            if self._is_builtin(name):
                override = {}
                if p.get("api_key"):
                    override["api_key"] = p["api_key"]
                if p.get("base_url"):
                    override["base_url"] = p["base_url"]
                if p.get("model"):
                    override["model"] = p["model"]
                if override:
                    self._runtime_providers[name] = override
            else:
                # 自定义 provider：完整存储
                self._runtime_providers[name] = {
                    "name": name,
                    "api_key": p.get("api_key", ""),
                    "base_url": p.get("base_url", ""),
                    "model": p.get("model", ""),
                }
        self._active_provider = active

    def remove_provider(self, name: str) -> bool:
        """删除自定义 provider"""
        if self._is_builtin(name):
            return False
        if name in self._runtime_providers:
            del self._runtime_providers[name]
            if self._active_provider == name:
                self._active_provider = self.AI_PROVIDERS[0]["name"]
            return True
        return False

    # DeepSeek API（向前兼容）
    DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/beta")
    _runtime_api_key: str | None = None

    def get_deepseek_api_key(self) -> str:
        return self._runtime_api_key or self.DEEPSEEK_API_KEY

    def set_deepseek_api_key(self, key: str) -> None:
        self._runtime_api_key = key

    # --- 阿里云 DashScope/MaaS API（RAG 视觉理解 + 向量检索 + LLM 报告生成）---
    # 配置来源优先级：运行时（前端保存会写 .env + os.environ）> 系统环境变量 > 内置默认。
    # 注意：以下均为 property，每次访问实时读 os.environ，前端保存后无需重启即可生效。
    _ALIYUN_ENV_MAP = {
        "api_key": "ALIYUN_API_KEY",
        "base_url": "ALIYUN_BASE_URL",
        "vl_model": "ALIYUN_VL_MODEL",
        "llm_model": "ALIYUN_LLM_MODEL",
        "report_model": "ALIYUN_REPORT_MODEL",
        "embed_model": "ALIYUN_EMBED_MODEL",
    }
    # 默认标准 DashScope 兼容端点；用户可覆盖为自己的 MaaS 地址
    _DEFAULT_ALIYUN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    @property
    def ALIYUN_API_KEY(self) -> str:
        return os.environ.get("ALIYUN_API_KEY", "")

    @property
    def ALIYUN_BASE_URL(self) -> str:
        return os.environ.get("ALIYUN_BASE_URL", self._DEFAULT_ALIYUN_BASE_URL)

    @property
    def ALIYUN_VL_MODEL(self) -> str:
        return os.environ.get("ALIYUN_VL_MODEL", "qwen-vl-plus")

    @property
    def ALIYUN_LLM_MODEL(self) -> str:
        return os.environ.get("ALIYUN_LLM_MODEL", "qwen-plus")

    @property
    def ALIYUN_REPORT_MODEL(self) -> str:
        return os.environ.get("ALIYUN_REPORT_MODEL", "glm-5.2")

    @property
    def ALIYUN_EMBED_MODEL(self) -> str:
        return os.environ.get("ALIYUN_EMBED_MODEL", "text-embedding-v3")

    @property
    def aliyun_enabled(self) -> bool:
        """阿里云能力是否可用（配置了 API Key）。"""
        return bool(self.ALIYUN_API_KEY)

    def get_aliyun_config(self) -> dict:
        """返回脱敏后的 ALIYUN 配置，供前端展示（key 只给是否已配置）。"""
        return {
            "has_api_key": self.aliyun_enabled,
            "base_url": self.ALIYUN_BASE_URL,
            "vl_model": self.ALIYUN_VL_MODEL,
            "llm_model": self.ALIYUN_LLM_MODEL,
            "report_model": self.ALIYUN_REPORT_MODEL,
            "embed_model": self.ALIYUN_EMBED_MODEL,
        }

    def save_aliyun_config(self, config: dict) -> None:
        """把非空的 ALIYUN 配置写入 os.environ（立即生效）并持久化到 .env。

        空/缺失字段保持原值不动，与 provider"留空则保留"的语义一致，避免误清空。
        """
        for field, env_key in self._ALIYUN_ENV_MAP.items():
            value = config.get(field)
            if value:
                os.environ[env_key] = str(value)
                set_key(_ENV_FILE, env_key, str(value))

    # --- 路径工具 ---

    def upload_path(self, *parts: str) -> str:
        return os.path.join(self.UPLOAD_DIR, *parts)

    def result_path(self, *parts: str) -> str:
        return os.path.join(self.RESULT_DIR, *parts)

    def ensure_dirs(self) -> None:
        os.makedirs(self.UPLOAD_DIR, exist_ok=True)
        os.makedirs(self.RESULT_DIR, exist_ok=True)
        os.makedirs(self.CAMERA_PROFILE_DIR, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
