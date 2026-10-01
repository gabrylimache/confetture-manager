from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_mode: Literal["admin", "public"] = "admin"
    secret_key: str = ""
    database_url: str = "sqlite:///./data/confetture.db"
    enable_docs: bool = True
    publish_token: str = ""
    backup_dir: Path = Path("backups")
    gh_pages_repo: str = ""
    gh_pages_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
