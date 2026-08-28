from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class College(TimestampMixin, Base):
    __tablename__ = "colleges"

    id: Mapped[int] = mapped_column(primary_key=True)
    # 内部短码（如 "HK"），与教务编码的映射在 Phase 4 抓取时补充
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    # 长安/友谊；学院常跨校区，导入时不确定的先留空
    campus: Mapped[str | None] = mapped_column(String(16), nullable=True)
