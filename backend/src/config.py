import os
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LEARNING_OS_", env_file=ROOT / ".env", extra="ignore")

    data_dir: Path = ROOT / "data"
    host: str = "127.0.0.1"
    port: int = 8000
    codex_executable: str = "codex"
    windows_sandbox: Literal["mxc", "elevated"] = "mxc"
    gateway_url: str = "http://127.0.0.1:8000/api/v1/gateway"
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_api_key: str = Field(default_factory=lambda: os.getenv("DEEPSEEK_API_KEY", ""), repr=False)
    model: str = "deepseek-flash"
    exercise_timeout_ms: int = 15000
    output_limit: int = 65536

    @property
    def database_url(self):
        return f"sqlite+aiosqlite:///{(self.data_dir / 'learning.db').as_posix()}"


settings = Settings()
