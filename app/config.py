from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"


class Settings(BaseSettings):
    app_name: str = "PS Club Booking MVP"
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = 8010
    database_url: str
    internal_api_key: str = "change-me"
    manager_chat_id: str = "replace_me"
    admin_ids: str = "1542302507"
    telegram_bot_token: str = "replace_me"

    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH),
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
