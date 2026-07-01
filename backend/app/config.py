"""App settings loaded from environment / .env (12-factor)."""

from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    teracyte_base_url: str = "https://assignment-server-rv-866595813231.us-central1.run.app"
    database_url: str = "sqlite:///../data/data.db"
    cors_origins: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    log_level: str = "INFO"


settings = Settings()
