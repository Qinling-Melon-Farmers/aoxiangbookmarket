from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class AuthCode(TimestampMixin, Base):
    """邮箱验证码。码值只存哈希，校验错误达上限即整码作废。"""

    __tablename__ = "auth_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    campus_email: Mapped[str] = mapped_column(String(255), index=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    purpose: Mapped[str] = mapped_column(String(32), default="register")  # register/reset
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    error_count: Mapped[int] = mapped_column(default=0)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
