from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Environment variables, else the repo-root .env (copy .env.example to start).
    model_config = SettingsConfigDict(
        env_file=Path(__file__).parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = "decant_dev_password"
    postgres_db: str = "decant"

    clickhouse_host: str = "127.0.0.1"
    clickhouse_port: int = 8123
    clickhouse_username: str = "default"
    clickhouse_password: str = ""
    clickhouse_secure: bool = False
    clickhouse_trace_db: str = "decant"

    judge_url: str = "http://127.0.0.1:8100"  # judge/server.py
    judge_timeout_seconds: float = 1800
    judge_batch_size: int = 32  # traces per judge call; small so a CPU judge answers well inside the timeout

    # First start only: create this admin if the database has no users yet.
    admin_email: str | None = None
    admin_password: str | None = None
    admin_name: str = "Admin"

    session_secret: str = "dev-only-change-me"
    cookie_secure: bool = False


settings = Settings()
