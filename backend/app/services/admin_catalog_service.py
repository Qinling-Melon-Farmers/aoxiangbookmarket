"""管理员课程、教材和别名维护。"""

import unicodedata

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.core.text_normalization import normalize_isbn
from app.models.course import Course, CourseAlias, Textbook, TextbookAlias
from app.schemas.admin import CourseRevisionIn, TextbookRevisionIn
from app.services import admin_audit_service


def _clean_alias(value: str) -> str:
    alias = " ".join(unicodedata.normalize("NFKC", value).split())
    if not alias:
        raise Conflict("别名不能为空")
    return alias


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(unicodedata.normalize("NFKC", value).split())
    return cleaned or None


async def get_course(db: AsyncSession, course_id: int) -> Course:
    course = await db.get(Course, course_id)
    if course is None:
        raise NotFound("课程不存在")
    return course


async def get_textbook(db: AsyncSession, textbook_id: int) -> Textbook:
    textbook = await db.get(Textbook, textbook_id)
    if textbook is None:
        raise NotFound("教材不存在")
    return textbook


async def list_course_aliases(
    db: AsyncSession, course_id: int, *, limit: int, offset: int
) -> tuple[list[CourseAlias], int]:
    await get_course(db, course_id)
    condition = CourseAlias.course_id == course_id
    total = await db.scalar(select(func.count()).select_from(CourseAlias).where(condition))
    aliases = list(
        (
            await db.scalars(
                select(CourseAlias)
                .where(condition)
                .order_by(CourseAlias.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
    )
    return aliases, int(total or 0)


async def list_textbook_aliases(
    db: AsyncSession, textbook_id: int, *, limit: int, offset: int
) -> tuple[list[TextbookAlias], int]:
    await get_textbook(db, textbook_id)
    condition = TextbookAlias.textbook_id == textbook_id
    total = await db.scalar(select(func.count()).select_from(TextbookAlias).where(condition))
    aliases = list(
        (
            await db.scalars(
                select(TextbookAlias)
                .where(condition)
                .order_by(TextbookAlias.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
    )
    return aliases, int(total or 0)


async def revise_course(
    db: AsyncSession, course_id: int, data: CourseRevisionIn, *, actor_user_id: int
) -> Course:
    course = await get_course(db, course_id)
    course.name = " ".join(unicodedata.normalize("NFKC", data.name).split())
    admin_audit_service.add_entry(
        db,
        actor_user_id=actor_user_id,
        action="course.revised",
        target_type="course",
        target_id=course.id,
    )
    await db.commit()
    await db.refresh(course)
    return course


async def revise_textbook(
    db: AsyncSession, textbook_id: int, data: TextbookRevisionIn, *, actor_user_id: int
) -> Textbook:
    textbook = await get_textbook(db, textbook_id)
    fields = data.model_fields_set
    if "title" in fields:
        textbook.title = " ".join(unicodedata.normalize("NFKC", data.title or "").split())
    if "isbn" in fields:
        try:
            textbook.isbn = normalize_isbn(data.isbn)
        except ValueError as exc:
            raise Conflict(str(exc)) from exc
    if "author" in fields:
        textbook.author = _clean_optional(data.author)
    if "publisher" in fields:
        textbook.publisher = _clean_optional(data.publisher)
    if "edition" in fields:
        textbook.edition = _clean_optional(data.edition)
    admin_audit_service.add_entry(
        db,
        actor_user_id=actor_user_id,
        action="textbook.revised",
        target_type="textbook",
        target_id=textbook.id,
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise Conflict("ISBN 已由另一教材使用") from exc
    await db.refresh(textbook)
    return textbook


async def add_course_alias(
    db: AsyncSession, course_id: int, value: str, *, actor_user_id: int
) -> CourseAlias:
    if await db.get(Course, course_id) is None:
        raise NotFound("课程不存在")
    alias = CourseAlias(course_id=course_id, alias=_clean_alias(value), source="manual")
    db.add(alias)
    try:
        await db.flush()
        admin_audit_service.add_entry(
            db,
            actor_user_id=actor_user_id,
            action="course_alias.created",
            target_type="course_alias",
            target_id=alias.id,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise Conflict("课程别名已存在") from exc
    await db.refresh(alias)
    return alias


async def add_textbook_alias(
    db: AsyncSession, textbook_id: int, value: str, *, actor_user_id: int
) -> TextbookAlias:
    if await db.get(Textbook, textbook_id) is None:
        raise NotFound("教材不存在")
    alias = TextbookAlias(textbook_id=textbook_id, alias=_clean_alias(value), source="manual")
    db.add(alias)
    try:
        await db.flush()
        admin_audit_service.add_entry(
            db,
            actor_user_id=actor_user_id,
            action="textbook_alias.created",
            target_type="textbook_alias",
            target_id=alias.id,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise Conflict("教材别名已存在") from exc
    await db.refresh(alias)
    return alias


async def delete_course_alias(
    db: AsyncSession, course_id: int, alias_id: int, *, actor_user_id: int
) -> None:
    alias = await db.get(CourseAlias, alias_id)
    if alias is None or alias.course_id != course_id:
        raise NotFound("课程别名不存在")
    admin_audit_service.add_entry(
        db,
        actor_user_id=actor_user_id,
        action="course_alias.deleted",
        target_type="course_alias",
        target_id=alias.id,
    )
    await db.delete(alias)
    await db.commit()


async def delete_textbook_alias(
    db: AsyncSession, textbook_id: int, alias_id: int, *, actor_user_id: int
) -> None:
    alias = await db.get(TextbookAlias, alias_id)
    if alias is None or alias.textbook_id != textbook_id:
        raise NotFound("教材别名不存在")
    admin_audit_service.add_entry(
        db,
        actor_user_id=actor_user_id,
        action="textbook_alias.deleted",
        target_type="textbook_alias",
        target_id=alias.id,
    )
    await db.delete(alias)
    await db.commit()
