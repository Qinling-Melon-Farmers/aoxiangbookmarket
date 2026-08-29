"""课程目录、教学班与教材模型。"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.core.text_normalization import normalize_search_text
from app.db.base import Base, TimestampMixin


class CatalogImportRun(TimestampMixin, Base):
    """一次经过校验的目录快照导入。"""

    __tablename__ = "catalog_import_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    source: Mapped[str] = mapped_column(String(64), index=True)
    schema_version: Mapped[str] = mapped_column(String(32))
    exported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    terms: Mapped[list[str]] = mapped_column(JSON)
    input_sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    stats: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)


class Course(TimestampMixin, Base):
    """跨学期稳定的课程目录项。"""

    __tablename__ = "courses"
    __table_args__ = (
        Index("ix_courses_name", "name"),
        Index("ix_courses_normalized_name", "normalized_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    normalized_name: Mapped[str] = mapped_column(String(128))

    aliases: Mapped[list["CourseAlias"]] = relationship(
        back_populates="course", cascade="all, delete-orphan", lazy="selectin"
    )
    offerings: Mapped[list["CourseOffering"]] = relationship(
        back_populates="course", cascade="all, delete-orphan", lazy="selectin"
    )

    @validates("name")
    def _set_normalized_name(self, _key: str, value: str) -> str:
        self.normalized_name = normalize_search_text(value)
        return value.strip()


class CourseAlias(TimestampMixin, Base):
    """经过人工审查的课程别名。"""

    __tablename__ = "course_aliases"
    __table_args__ = (
        UniqueConstraint("course_id", "alias", name="uq_course_aliases_course_alias"),
        Index("ix_course_aliases_alias", "alias"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(128))
    source: Mapped[str] = mapped_column(String(64), default="reviewed_seed")

    course: Mapped[Course] = relationship(back_populates="aliases")


class TeachingUnit(TimestampMixin, Base):
    """教务开课单位，不与学生所属学院混用。"""

    __tablename__ = "teaching_units"
    __table_args__ = (
        UniqueConstraint("source", "source_code", name="uq_teaching_units_source_source_code"),
        Index("ix_teaching_units_normalized_name", "normalized_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(64))
    source_code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(128))
    normalized_name: Mapped[str] = mapped_column(String(128))
    college_id: Mapped[int | None] = mapped_column(
        ForeignKey("colleges.id", ondelete="SET NULL"), nullable=True, index=True
    )

    offerings: Mapped[list["CourseOffering"]] = relationship(
        back_populates="teaching_unit", lazy="selectin"
    )
    college = relationship("College", lazy="selectin")

    @validates("name")
    def _set_normalized_name(self, _key: str, value: str) -> str:
        self.normalized_name = normalize_search_text(value)
        return value.strip()


class CourseOffering(TimestampMixin, Base):
    """某一学期的具体教学班快照。"""

    __tablename__ = "course_offerings"
    __table_args__ = (
        UniqueConstraint(
            "source",
            "term",
            "external_id",
            name="uq_course_offerings_source_term_external_id",
        ),
        Index("ix_course_offerings_course_term", "course_id", "term"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), index=True
    )
    teaching_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("teaching_units.id", ondelete="SET NULL"), nullable=True
    )
    import_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("catalog_import_runs.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(64))
    external_id: Mapped[str] = mapped_column(String(128))
    lesson_code: Mapped[str] = mapped_column(String(64))
    term: Mapped[str] = mapped_column(String(32))
    credit: Mapped[float | None] = mapped_column(Float, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    course: Mapped[Course] = relationship(back_populates="offerings")
    teaching_unit: Mapped[TeachingUnit | None] = relationship(back_populates="offerings")
    import_run: Mapped[CatalogImportRun | None] = relationship()
    textbook_links: Mapped[list["OfferingTextbook"]] = relationship(
        back_populates="offering", cascade="all, delete-orphan", lazy="selectin"
    )
    textbooks: Mapped[list["Textbook"]] = relationship(
        secondary="offering_textbooks", viewonly=True, lazy="selectin"
    )


class Textbook(TimestampMixin, Base):
    __tablename__ = "textbooks"
    __table_args__ = (Index("ix_textbooks_normalized_title", "normalized_title"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    normalized_title: Mapped[str] = mapped_column(String(255))
    isbn: Mapped[str | None] = mapped_column(String(13), nullable=True, unique=True, index=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(128), nullable=True)
    edition: Mapped[str | None] = mapped_column(String(64), nullable=True)

    aliases: Mapped[list["TextbookAlias"]] = relationship(
        back_populates="textbook", cascade="all, delete-orphan", lazy="selectin"
    )

    @validates("title")
    def _set_normalized_title(self, _key: str, value: str) -> str:
        self.normalized_title = normalize_search_text(value)
        return value.strip()


class TextbookAlias(TimestampMixin, Base):
    """经过人工审查的教材别名。"""

    __tablename__ = "textbook_aliases"
    __table_args__ = (
        UniqueConstraint("textbook_id", "alias", name="uq_textbook_aliases_textbook_alias"),
        Index("ix_textbook_aliases_alias", "alias"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    textbook_id: Mapped[int] = mapped_column(
        ForeignKey("textbooks.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(Text, default="reviewed_seed")

    textbook: Mapped[Textbook] = relationship(back_populates="aliases")


class OfferingTextbook(Base):
    """教学班与详情页明确教材之间的关系。"""

    __tablename__ = "offering_textbooks"

    offering_id: Mapped[int] = mapped_column(
        ForeignKey("course_offerings.id", ondelete="CASCADE"), primary_key=True
    )
    textbook_id: Mapped[int] = mapped_column(
        ForeignKey("textbooks.id", ondelete="RESTRICT"), primary_key=True
    )
    source: Mapped[str] = mapped_column(String(64))

    offering: Mapped[CourseOffering] = relationship(back_populates="textbook_links")
    textbook: Mapped[Textbook] = relationship()
