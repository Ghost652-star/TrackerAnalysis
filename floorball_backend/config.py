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

    # --- AI Provider 配置 ---
    # 内置默认列表（从环境变量读取 fallback）
    AI_PROVIDERS = [
        {
            "name": "deepseek",
            "api_key": os.environ.get("DEEPSEEK_API_KEY", "sk-30ab1bdc0e4d40bbb3041a67bdb6007d"),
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
    DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "sk-30ab1bdc0e4d40bbb3041a67bdb6007d")
    DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/beta")
    _runtime_api_key: str | None = None

    def get_deepseek_api_key(self) -> str:
        return self._runtime_api_key or self.DEEPSEEK_API_KEY

    def set_deepseek_api_key(self, key: str) -> None:
        self._runtime_api_key = key

    # --- 路径工具 ---

    def upload_path(self, *parts: str) -> str:
        return os.path.join(self.UPLOAD_DIR, *parts)

    def result_path(self, *parts: str) -> str:
        return os.path.join(self.RESULT_DIR, *parts)

    def ensure_dirs(self) -> None:
        os.makedirs(self.UPLOAD_DIR, exist_ok=True)
        os.makedirs(self.RESULT_DIR, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
