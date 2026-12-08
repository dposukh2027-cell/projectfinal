from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Smart Support & Incident Triage"
    app_version: str = "1.0.0"
    app_env: Literal["development", "test", "production"] = "development"
    app_commit: str = "unknown"
    database_url: str = "sqlite:///./support.db"
    jwt_secret: SecretStr = SecretStr("development-only-change-this-secret-32chars")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    ai_enabled: bool = True
    ai_provider: Literal["mock", "recorded", "openai", "ollama"] = "ollama"
    ai_recorded_mode: Literal["replay", "record", "passthrough"] = "replay"
    ai_model: str = "qwen2.5:3b"
    ai_base_url: str = "http://127.0.0.1:11434/v1"
    ai_api_key: SecretStr | None = None
    ai_timeout_seconds: float = 45.0
    ai_total_deadline_seconds: float = 90.0
    ai_max_retries: int = 1
    ai_failure_threshold: int = 3
    ai_circuit_recovery_seconds: int = 30
    ai_max_concurrency: int = 8
    ai_daily_budget: int = 10000
    ai_user_daily_limit: int = 50
    ai_cache_ttl_seconds: int = 300
    ai_recordings_file: str = "data/recordings.json"
    log_file: str = "logs/app.jsonl"
    log_max_bytes: int = 10485760
    log_backup_count: int = 3
    allowed_origins: str = "http://localhost:8000"

    @field_validator("access_token_minutes", "ai_max_concurrency", "ai_daily_budget", "ai_user_daily_limit")
    @classmethod
    def positive_values(cls, value: int) -> int:
        if value < 1:
            raise ValueError("value must be positive")
        return value

    @model_validator(mode="after")
    def validate_runtime(self) -> "Settings":
        if self.app_env == "production" and len(self.jwt_secret.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 characters in production")
        if self.ai_provider in {"openai", "ollama"} and self.ai_enabled and not self.ai_base_url:
            raise ValueError("AI_BASE_URL is required for the selected AI provider")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
