"""Settings from environment variables (prefix KJS_). Company rules live in the settings table, not here."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
DEV_SECRET = "development-only-secret-change-me-please"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KJS_", env_file=ROOT / ".env", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+asyncpg://kjs_app:dev@127.0.0.1:55432/kjs_people"
    migration_database_url: str = "postgresql+asyncpg://kjs_owner:dev@127.0.0.1:55432/kjs_people"
    redis_url: str = ""  # empty is allowed in development only
    secret_key: str = DEV_SECRET  # signs access tokens and codes
    data_key: str = DEV_SECRET  # encrypts face templates. Losing it means everyone enrols again
    cors_origins: list[str] = Field(default_factory=list)  # only for the browser preview of the phone app
    trusted_proxies: int = 0  # how many proxies stand in front, to read the caller's address

    storage: Literal["local", "s3"] = "local"
    storage_dir: Path = ROOT / "var" / "files"
    s3_endpoint: str = ""
    s3_bucket: str = ""
    s3_key: str = ""
    s3_secret: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "KJS People <no-reply@localhost>"

    face_models_dir: Path = ROOT / "var" / "models"
    face_threads: int = 2
    dev_login_code: str = ""  # a fixed code for demos; refused in production

    @property
    def production(self) -> bool:
        return self.env == "production"

    @model_validator(mode="after")
    def safe_in_production(self) -> "Settings":
        if not self.production:
            return self
        wrong = [
            name
            for name, bad in {
                "KJS_SECRET_KEY": self.secret_key == DEV_SECRET or len(self.secret_key) < 32,
                "KJS_DATA_KEY": self.data_key in (DEV_SECRET, self.secret_key) or len(self.data_key) < 32,
                "KJS_REDIS_URL": not self.redis_url,
                "KJS_STORAGE": self.storage != "s3" or not self.s3_bucket,
                "KJS_SMTP_HOST": not self.smtp_host,
                "KJS_DEV_LOGIN_CODE": bool(self.dev_login_code),
                "KJS_CORS_ORIGINS": "*" in self.cors_origins,
            }.items()
            if bad
        ]
        if wrong:
            raise ValueError(f"not safe for production, check: {', '.join(wrong)}")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
