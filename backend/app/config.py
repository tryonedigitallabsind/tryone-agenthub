"""Settings come from environment variables (see .env.example)."""
import os
from functools import lru_cache
from pathlib import Path


def _list(name: str, default: str) -> list[str]:
    return [v.strip().lower() for v in os.getenv(name, default).split(",") if v.strip()]


class Settings:
    def __init__(self) -> None:
        self.data_dir = Path(os.getenv("AGENTHUB_DATA_DIR", "data")).resolve()
        self.database_url = os.getenv("AGENTHUB_DATABASE_URL", f"sqlite:///{self.data_dir}/agenthub.sqlite3")
        self.allowed_hosts = _list("AGENTHUB_ALLOWED_HOSTS", "localhost,127.0.0.1,::1")
        self.cookie_secure = os.getenv("AGENTHUB_COOKIE_SECURE", "false").lower() == "true"
        self.allow_registration = os.getenv("AGENTHUB_ALLOW_REGISTRATION", "false").lower() == "true"
        self.workers = int(os.getenv("AGENTHUB_WORKERS", "2"))
        self.max_upload_mb = int(os.getenv("AGENTHUB_MAX_UPLOAD_MB", "5"))
        self.ollama_url = os.getenv("AGENTHUB_OLLAMA_URL", "http://127.0.0.1:11434")
        # Private hosts the http_request tool may reach. Empty by default.
        self.allowed_private_hosts = _list("AGENTHUB_ALLOWED_PRIVATE_HOSTS", "")
        # Plugins are code you install yourself: "package.module:ToolClass,..."
        self.plugins = [v.strip() for v in os.getenv("AGENTHUB_PLUGINS", "").split(",") if v.strip()]
        self.static_dir = Path(os.getenv("AGENTHUB_STATIC_DIR", str(Path(__file__).parents[2] / "frontend" / "dist")))


@lru_cache
def get_settings() -> Settings:
    return Settings()
