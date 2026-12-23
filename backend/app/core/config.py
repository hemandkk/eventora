from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_env: str = "development"
    app_secret_key: str = "change-me-to-a-long-random-string"
    mfa_encryption_key: str = ""
    # Relative to the backend directory; see app.modules.program.fetch_models.
    face_model_dir: str = "models"
    database_url: str = "postgresql+psycopg://eventora:eventora@localhost:5432/eventora"
    test_database_url: str = "postgresql+psycopg://eventora:eventora@localhost:5433/eventora_test"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    session_cookie_name: str = "eventora_session"
    csrf_cookie_name: str = "eventora_csrf"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    session_ttl_seconds: int = 86400
    cors_origins: str = "http://localhost:3000"
    seed_superadmin_email: str = "admin@eventora.com"
    seed_superadmin_password: str = "ChangeMeNow!23"
    seed_superadmin_name: str = "Eventora Super Admin"
    frontend_url: str = "http://localhost:3000"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@eventora.local"
    smtp_starttls: bool = True
    login_max_attempts: int = 5
    login_lockout_seconds: int = 900
    api_v1_prefix: str = "/api/v1"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env in {"development", "test"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
