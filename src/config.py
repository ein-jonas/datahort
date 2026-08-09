from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DATAHORT_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./datahort.db"
    file_storage_path: Path = Path("./data/files")
    max_upload_bytes: int = 25 * 1024 * 1024
    cors_origins: Annotated[list[str], NoDecode] = ["*"]
    admin_users: Annotated[list[str], NoDecode] = []
    session_cookie_name: str = "datahort_session"
    csrf_cookie_name: str = "datahort_csrf"
    session_days: int = 30
    cookie_secure: bool = False
    allow_development_identity: bool = True

    @field_validator("cors_origins", "admin_users", mode="before")
    @classmethod
    def split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
