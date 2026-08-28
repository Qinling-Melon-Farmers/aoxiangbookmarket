"""应用配置：全部来自环境变量 / backend/.env，参见 .env.example。"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ 目录（.env 与 SQLite 开发库的基准位置）
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"  # dev / prod
    app_name: str = "翱翔书库"
    secret_key: str = "dev-insecure-secret-change-me"

    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14

    # 开发期默认 SQLite 兜底；部署前切换 PostgreSQL（见 AGENTS.md §2）
    database_url: str = "sqlite+aiosqlite:///./aoxiang.db"

    # 未配置时验证码限流退化为进程内内存实现
    redis_url: str | None = None

    # 逗号分隔的校园邮箱后缀白名单
    campus_email_suffixes: str = "@mail.nwpu.edu.cn"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    smtp_host: str | None = None
    smtp_port: int = 465
    smtp_user: str | None = None
    smtp_pass: str | None = None
    smtp_from: str = "翱翔书库 <no-reply@example.com>"

    code_expire_seconds: int = 600
    code_resend_interval_seconds: int = 60
    code_daily_limit: int = 10
    code_max_verify_errors: int = 5

    upload_dir: str = str(BASE_DIR / "uploads")

    @property
    def is_dev(self) -> bool:
        return self.app_env == "dev"

    @property
    def campus_suffixes(self) -> list[str]:
        return [s.strip().lower() for s in self.campus_email_suffixes.split(",") if s.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [s.strip() for s in self.cors_origins.split(",") if s.strip()]

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_user and self.smtp_pass)


@lru_cache
def get_settings() -> Settings:
    return Settings()
