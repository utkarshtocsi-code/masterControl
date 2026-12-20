"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    nexus_env: str = "development"
    nexus_host: str = "127.0.0.1"
    nexus_port: int = 8443

    database_url: str = "sqlite:///./nexus_admin.db"

    # Security
    jwt_secret_key: str = "CHANGE_ME_DEV_ONLY_REPLACE_IN_PRODUCTION"
    jwt_algorithm: str = "HS256"
    fernet_key: str = ""
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8443"

    # Remote Desktop (MeshCentral)
    meshcentral_url: str = "https://localhost:4430"
    meshcentral_api_token: str = ""
    meshcentral_enabled: bool = False

    # Agent File Manager Defaults
    agent_allowed_paths: str = r"C:\Users\Public"

    # Optional Organization Enrollment Code
    enrollment_code: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
