from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "mysql+aiomysql://squad:squad@127.0.0.1:3307/squadauction"
    jwt_secret: str = Field(default="dev-only-change-me-please-32-bytes-min", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 120
    ws_ticket_seconds: int = 30
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"]

    # tests shorten these
    min_lot_seconds: int = 10
    lot_gap_seconds: float = 3.0
    worker_interval_seconds: float = 0.25

    # ip_rate_limit_scale is raised in tests since they all come from one IP
    ip_rate_limit_scale: float = 1.0
    ws_max_message_bytes: int = 4096
    ws_messages_per_second: float = 8.0
    ws_max_connections_per_user: int = 5
    ws_send_queue_size: int = 256


@lru_cache
def get_settings() -> Settings:
    return Settings()
