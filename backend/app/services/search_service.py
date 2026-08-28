"""模糊搜索。开发 SQLite 用 LIKE；PostgreSQL 部署后自动受益于
pg_trgm GIN 索引（迁移里建），SQL 兼容两种方言，见 AGENTS.md §6。"""

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Course, Textbook, TextbookAlias
from app.models.enums import ON_SALE
from app.models.listing import Listing

ESCAPE = "\\"


def _like_pattern(q: str) -> str:
    escaped = (
        q.replace(ESCAPE, ESCAPE + ESCAPE)
        .replace("%", ESCAPE + "%")
        .replace("_", ESCAPE + "_")
    )
    return f"%{escaped}%"


def _rank_by_exact(column, q: str):
    """精确/前缀命中排前，再按列名排序，保证"高数"能排到包含"高等数学"之前。"""
    pattern = f"{q}%"
    return case(
        (column == q, 0),
        (column.ilike(pattern, escape=ESCAPE), 1),
        else_=2,
    )


async def search_courses(
    db: AsyncSession, q: str, *, limit: int = 20, offset: int = 0
) -> tuple[list[Course], int]:
    pattern = _like_pattern(q)
    condition = or_(
        Course.course_code.ilike(pattern, escape=ESCAPE),
        Course.name.ilike(pattern, escape=ESCAPE),
    )
    total = (
        await db.execute(select(func.count()).select_from(Course).where(condition))
    ).scalar_one()
    stmt = (
        select(Course)
        .where(condition)
        .order_by(
            _rank_by_exact(Course.course_code, q),
            _rank_by_exact(Course.name, q),
            Course.course_code,
        )
        .limit(limit)
        .offset(offset)
    )
    return list((await db.execute(stmt)).scalars().unique().all()), total


async def search_textbooks(
    db: AsyncSession, q: str, *, limit: int = 20, offset: int = 0
) -> tuple[list[tuple[Textbook, int]], int]:
    """按教材名/ISBN/别名模糊搜索，附带在售数量。返回 ([(教材, 在售数)], 总数)。"""
    pattern = _like_pattern(q)
    alias_hit = select(TextbookAlias.textbook_id).where(
        TextbookAlias.alias.ilike(pattern, escape=ESCAPE)
    )
    condition = or_(
        Textbook.title.ilike(pattern, escape=ESCAPE),
        Textbook.isbn.ilike(pattern, escape=ESCAPE),
        alias_hit.exists(),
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
    stmt = (
        select(Textbook, func.coalesce(on_sale.c.cnt, 0).label("on_sale_count"))
        .outerjoin(on_sale, on_sale.c.textbook_id == Textbook.id)
        .where(condition)
        .order_by(_rank_by_exact(Textbook.title, q), Textbook.id)
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()
    return [(row[0], int(row[1])) for row in rows], total
