from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # 本科学号 10 位数字；放宽到 6-15 位为硕士/博士预留
    student_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    real_name: Mapped[str] = mapped_column(String(64))
    student_type: Mapped[str] = mapped_column(String(16), default="本科")
    grade: Mapped[int]  # 入学年份，如 2026
    college_id: Mapped[int | None] = mapped_column(
        ForeignKey("colleges.id"), nullable=True
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # 微信/QQ 等，自愿填；仅登录用户可见（见 AGENTS.md §5.4）
    contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(16), default="student")
    status: Mapped[str] = mapped_column(String(16), default="待验证")

    college = relationship("College", lazy="selectin")

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"
