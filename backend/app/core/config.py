"""应用配置：全部来自环境变量 / backend/.env，参见 .env.example。"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ 目录（.env 与 SQLite 开发库的基准位置）
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["dev", "prod"] = "dev"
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
    trusted_proxy_ips: str = ""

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
    private_upload_dir: str = str(BASE_DIR / "private_uploads")
    verification_encryption_key: str | None = None
    verification_max_file_bytes: int = 5 * 1024 * 1024
    verification_max_files: int = 2
    listing_image_max_file_bytes: int = 5 * 1024 * 1024
    listing_image_max_files: int = 9
    image_max_pixels: int = 20_000_000
    # 必须容纳两张 5MB 审核图及 multipart 边界开销；单文件限制仍由业务层执行。
    max_request_body_bytes: int = 12 * 1024 * 1024

    register_rate_limit: str = "5/hour"
    login_rate_limit: str = "10/5minute"
    send_code_ip_rate_limit: str = "10/hour"
    verification_upload_rate_limit: str = "3/day"
    message_rate_limit: str = "30/minute"
    search_rate_limit: str = "120/minute"

    @model_validator(mode="after")
    def validate_environment(self) -> "Settings":
        """生产环境必须显式提供完整的安全与基础设施配置。"""
        if self.max_request_body_bytes <= 0:
            raise ValueError("MAX_REQUEST_BODY_BYTES 必须为正整数")
        public_root = Path(self.upload_dir).resolve()
        private_root = Path(self.private_upload_dir).resolve()
        if private_root == public_root or private_root.is_relative_to(public_root):
            raise ValueError("PRIVATE_UPLOAD_DIR 不得位于公开 UPLOAD_DIR 内")
        if self.app_env != "prod":
            return self
        if (
            len(self.secret_key) < 32
            or len(set(self.secret_key)) < 8
            or self.secret_key
            in {
                "dev-insecure-secret-change-me",
                "change-me-to-a-long-random-string",
            }
        ):
            raise ValueError("生产环境 SECRET_KEY 必须是至少 32 位的随机值")
        if not self.database_url.startswith("postgresql+asyncpg://"):
            raise ValueError("生产环境 DATABASE_URL 必须使用 PostgreSQL asyncpg")
        if not self.redis_url or not self.redis_url.startswith(("redis://", "rediss://")):
            raise ValueError("生产环境必须配置 REDIS_URL")
        if not self.smtp_configured:
            raise ValueError("生产环境必须完整配置 SMTP_HOST/USER/PASS/FROM")
        if (
            not self.verification_encryption_key
            or len(self.verification_encryption_key) < 32
            or len(set(self.verification_encryption_key)) < 8
            or self.verification_encryption_key
            in {
                "change-me-to-a-long-random-string",
                "dev-insecure-secret-change-me",
            }
        ):
            raise ValueError("生产环境 VERIFICATION_ENCRYPTION_KEY 必须是至少 32 位的随机值")
        if self.verification_encryption_key == self.secret_key:
            raise ValueError("生产环境 VERIFICATION_ENCRYPTION_KEY 不得复用 SECRET_KEY")
        if self.smtp_port not in {465, 587}:
            raise ValueError("生产环境 SMTP_PORT 只允许 465 或 587")
        return self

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
    def trusted_proxy_ip_set(self) -> set[str]:
        return {s.strip() for s in self.trusted_proxy_ips.split(",") if s.strip()}

    @property
    def smtp_configured(self) -> bool:
        return bool(
            self.smtp_host
            and self.smtp_user
            and self.smtp_pass
            and self.smtp_from
            and "no-reply@example.com" not in self.smtp_from
        )

    @property
    def smtp_implicit_tls(self) -> bool:
        return self.smtp_port == 465


@lru_cache
def get_settings() -> Settings:
    return Settings()
