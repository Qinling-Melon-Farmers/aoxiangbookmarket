from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # 学号属于私密身份字段，不得进入公开用户响应。
    student_id: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    nickname: Mapped[str] = mapped_column(String(64))
    student_type: Mapped[str] = mapped_column(String(16), default="本科")
    grade: Mapped[int]  # 入学年份，如 2026
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    campus_email: Mapped[str | None] = mapped_column(
        String(255), unique=True, index=True, nullable=True
    )
    password_hash: Mapped[str] = mapped_column(String(255))
    # 微信/QQ 等，自愿填；仅本人、管理员或同商品已有会话参与者可见。
    contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_method: Mapped[str] = mapped_column(String(32), default="email")
    role: Mapped[str] = mapped_column(String(16), default="student")
    status: Mapped[str] = mapped_column(String(16), default="待验证")

    college = relationship("College", lazy="selectin")

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"
