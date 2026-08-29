"""SQLite/PostgreSQL 兼容的课程与教材搜索。"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import case, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.core.text_normalization import normalize_isbn, normalize_search_text
from app.models.course import (
    Course,
    CourseAlias,
    CourseOffering,
    Textbook,
    TextbookAlias,
)
from app.models.enums import ON_SALE
from app.models.listing import Listing

ESCAPE = "\\"


@dataclass
class CourseSearchResult:
    course: Course
    latest_term: str | None
    available_terms: list[str]
    textbooks: list[Textbook]


def _escape_like(value: str) -> str:
    return (
        value.replace(ESCAPE, ESCAPE + ESCAPE).replace("%", ESCAPE + "%").replace("_", ESCAPE + "_")
    )


def _like_pattern(q: str) -> str:
    return f"%{_escape_like(q)}%"


def _rank_by_exact(column: Any, q: str) -> Any:
    """精确、前缀、包含命中依次排序。"""
    return case(
        (func.lower(column) == q.casefold(), 0),
        (column.ilike(f"{_escape_like(q)}%", escape=ESCAPE), 1),
        else_=2,
    )


def _is_postgresql(db: AsyncSession) -> bool:
    bind = db.get_bind()
    return bool(bind is not None and bind.dialect.name == "postgresql")


async def search_courses(
    db: AsyncSession,
    q: str,
    *,
    term_key: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[CourseSearchResult], int]:
    query = q.strip()
    if not query:
        return [], 0
    pattern = _like_pattern(query)
    normalized_query = normalize_search_text(query)
    alias_hit = select(CourseAlias.id).where(
        CourseAlias.course_id == Course.id,
        CourseAlias.alias.ilike(pattern, escape=ESCAPE),
    )
    conditions: list[Any] = [
        Course.course_code.ilike(pattern, escape=ESCAPE),
        Course.name.ilike(pattern, escape=ESCAPE),
        alias_hit.exists(),
    ]
    if normalized_query:
        conditions.append(
            Course.normalized_name.ilike(_like_pattern(normalized_query), escape=ESCAPE)
        )
    condition = or_(*conditions)
    alias_similarity = None
    if _is_postgresql(db):
        alias_similarity = (
            select(func.max(func.similarity(CourseAlias.alias, query)))
            .where(CourseAlias.course_id == Course.id)
            .scalar_subquery()
        )
        condition = or_(
            condition,
            func.similarity(Course.name, query) >= 0.15,
            func.similarity(Course.course_code, query) >= 0.15,
            func.coalesce(alias_similarity, 0.0) >= 0.15,
        )
    if term_key:
        term_hit = select(CourseOffering.id).where(
            CourseOffering.course_id == Course.id,
            CourseOffering.term == term_key,
            CourseOffering.term != "legacy",
            CourseOffering.active.is_(True),
        )
        condition = condition & term_hit.exists()
    total = (
        await db.execute(select(func.count()).select_from(Course).where(condition))
    ).scalar_one()

    ordering: list[Any] = [
        _rank_by_exact(Course.course_code, query),
        _rank_by_exact(Course.name, query),
    ]
    if _is_postgresql(db):
        assert alias_similarity is not None
        ordering.append(
            desc(
                func.greatest(
                    func.similarity(Course.name, query),
                    func.coalesce(alias_similarity, 0.0),
                )
            )
        )
    ordering.extend([Course.course_code, Course.id])
    courses = list(
        (
            await db.execute(
                select(Course).where(condition).order_by(*ordering).limit(limit).offset(offset)
            )
        )
        .scalars()
        .unique()
        .all()
    )
    results: list[CourseSearchResult] = []
    for course in courses:
        active = [
            offering
            for offering in course.offerings
            if offering.active and offering.term != "legacy"
        ]
        available_terms = sorted({offering.term for offering in active}, reverse=True)
        selected = (
            [offering for offering in active if offering.term == term_key] if term_key else active
        )
        by_id = {textbook.id: textbook for offering in selected for textbook in offering.textbooks}
        results.append(
            CourseSearchResult(
                course=course,
                latest_term=available_terms[0] if available_terms else None,
                available_terms=available_terms,
                textbooks=[by_id[key] for key in sorted(by_id)],
            )
        )
    return results, total


async def list_course_offerings(
    db: AsyncSession,
    course_id: int,
    *,
    term_key: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[CourseOffering], int]:
    """分页返回公开教学班目录，不包含人员、地点和容量字段。"""
    if await db.get(Course, course_id) is None:
        raise NotFound("课程不存在")
    condition = [
        CourseOffering.course_id == course_id,
        CourseOffering.active.is_(True),
        CourseOffering.term != "legacy",
    ]
    if term_key:
        condition.append(CourseOffering.term == term_key)
    total = (
        await db.execute(select(func.count()).select_from(CourseOffering).where(*condition))
    ).scalar_one()
    rows = (
        await db.execute(
            select(CourseOffering)
            .where(*condition)
            .order_by(
                CourseOffering.term.desc(),
                CourseOffering.lesson_code,
                CourseOffering.id,
            )
            .limit(limit)
            .offset(offset)
        )
    ).scalars()
    return list(rows.unique().all()), total


async def search_textbooks(
    db: AsyncSession, q: str, *, limit: int = 20, offset: int = 0
) -> tuple[list[tuple[Textbook, int]], int]:
    """按教材名、ISBN、人工别名搜索并附在售数量。"""
    query = q.strip()
    if not query:
        return [], 0
    pattern = _like_pattern(query)
    normalized_query = normalize_search_text(query)
    alias_hit = select(TextbookAlias.id).where(
        TextbookAlias.textbook_id == Textbook.id,
        TextbookAlias.alias.ilike(pattern, escape=ESCAPE),
    )
    conditions: list[Any] = [
        Textbook.title.ilike(pattern, escape=ESCAPE),
        Textbook.isbn.ilike(pattern, escape=ESCAPE),
        alias_hit.exists(),
    ]
    if normalized_query:
        conditions.append(
            Textbook.normalized_title.ilike(_like_pattern(normalized_query), escape=ESCAPE)
        )
    try:
        normalized_isbn = normalize_isbn(query)
    except ValueError:
        normalized_isbn = None
    if normalized_isbn:
        conditions.append(Textbook.isbn == normalized_isbn)
    condition = or_(*conditions)
    alias_similarity = None
    if _is_postgresql(db):
        alias_similarity = (
            select(func.max(func.similarity(TextbookAlias.alias, query)))
            .where(TextbookAlias.textbook_id == Textbook.id)
            .scalar_subquery()
        )
        condition = or_(
            condition,
            func.similarity(Textbook.title, query) >= 0.15,
            func.coalesce(alias_similarity, 0.0) >= 0.15,
        )
    on_sale = (
        select(Listing.textbook_id, func.count().label("cnt"))
        .where(Listing.status == ON_SALE)
        .group_by(Listing.textbook_id)
        .subquery()
    )
    total = (
        await db.execute(select(func.count()).select_from(Textbook).where(condition))
    ).scalar_one()
    ordering: list[Any] = [_rank_by_exact(Textbook.title, query)]
    if _is_postgresql(db):
        assert alias_similarity is not None
        ordering.append(
            desc(
                func.greatest(
                    func.similarity(Textbook.title, query),
                    func.coalesce(alias_similarity, 0.0),
                )
            )
        )
    ordering.append(Textbook.id)
    rows = (
        await db.execute(
            select(Textbook, func.coalesce(on_sale.c.cnt, 0).label("on_sale_count"))
            .outerjoin(on_sale, on_sale.c.textbook_id == Textbook.id)
            .where(condition)
            .order_by(*ordering)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [(row[0], int(row[1])) for row in rows], total
