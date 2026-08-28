from sqlalchemy import Column, Float, ForeignKey, Index, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Course(TimestampMixin, Base):
    __tablename__ = "courses"
    __table_args__ = (Index("ix_courses_name", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # 教务课程号；同名课程不同学期不重复建行
    course_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    college_id: Mapped[int | None] = mapped_column(
        ForeignKey("colleges.id"), nullable=True
    )
    # 开课学期，如 "2025-2026-2"，来自教务抓取
    term: Mapped[str | None] = mapped_column(String(32), nullable=True)
    credit: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 数据来源备注（抓取批次/人工录入）
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)

    college = relationship("College", lazy="selectin")
    textbooks = relationship(
        "Textbook", secondary="course_textbooks", lazy="selectin"
    )


class Textbook(TimestampMixin, Base):
    __tablename__ = "textbooks"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    isbn: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(128), nullable=True)
    edition: Mapped[str | None] = mapped_column(String(64), nullable=True)


# 课程 ↔ 教材 多对多（同一门课不同教学班可能用不同书）
course_textbooks = Table(
    "course_textbooks",
    Base.metadata,
    Column(
        "course_id",
        ForeignKey("courses.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "textbook_id",
        ForeignKey("textbooks.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class TextbookAlias(TimestampMixin, Base):
    """教材别名/俗称（如 "王道考研" 对应正式书名），模糊搜索时匹配，提高命中率。

    Phase 4 导入课程数据时一并维护；MVP 先建表。
    """

    __tablename__ = "textbook_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    textbook_id: Mapped[int] = mapped_column(
        ForeignKey("textbooks.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str] = mapped_column(String(255), index=True)
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
