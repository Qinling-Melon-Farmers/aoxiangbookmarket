"""教材身份规范化与共享解析服务。"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.core.text_normalization import (
    normalize_isbn,
    normalize_optional_text,
    normalize_search_text,
)
from app.models.course import Textbook


@dataclass(frozen=True)
class TextbookIdentity:
    normalized_title: str
    isbn: str | None
    author: str
    publisher: str
    edition: str


def normalize_textbook_identity(
    *,
    title: str,
    isbn: str | None = None,
    author: str | None = None,
    publisher: str | None = None,
    edition: str | None = None,
) -> TextbookIdentity:
    """生成 ISBN 优先、无 ISBN 时采用完整元数据组合的教材身份。"""
    return TextbookIdentity(
        normalized_title=normalize_search_text(title),
        isbn=normalize_isbn(isbn),
        author=normalize_optional_text(author),
        publisher=normalize_optional_text(publisher),
        edition=normalize_optional_text(edition),
    )


async def resolve_or_create(
    db: AsyncSession,
    *,
    textbook_id: int | None = None,
    inline: Any | None = None,
) -> Textbook:
    """供商品发布复用；按 ID 或内联教材安全解析，不只按标题合并。"""
    if textbook_id is not None:
        textbook = await db.get(Textbook, textbook_id)
        if textbook is None:
            raise NotFound("教材不存在")
        return textbook
    if inline is None:
        raise Conflict("必须提供 textbook_id 或内联教材")

    value = _inline_values(inline)
    try:
        identity = normalize_textbook_identity(**value)
    except ValueError as exc:
        raise Conflict(str(exc)) from exc
    textbook, ambiguous = await find_matching_textbook(db, identity)
    if ambiguous:
        raise Conflict("教材信息不足，无法区分同名不同版次")
    if textbook is not None:
        if identity.isbn and textbook.isbn is None:
            textbook.isbn = identity.isbn
            await db.flush()
        return textbook
    textbook = Textbook(
        title=value["title"],
        isbn=identity.isbn,
        author=value["author"],
        publisher=value["publisher"],
        edition=value["edition"],
        normalized_title=identity.normalized_title,
    )
    try:
        async with db.begin_nested():
            db.add(textbook)
            await db.flush()
    except IntegrityError as exc:
        existing, ambiguous = await find_matching_textbook(db, identity)
        if existing is not None and not ambiguous:
            return existing
        raise Conflict("教材已被并发创建，请重新选择") from exc
    return textbook


async def find_matching_textbook(
    db: AsyncSession, identity: TextbookIdentity
) -> tuple[Textbook | None, bool]:
    """返回唯一教材；第二个值表示输入存在不可可靠消歧。"""
    if identity.isbn:
        row = (
            await db.execute(select(Textbook).where(Textbook.isbn == identity.isbn))
        ).scalar_one_or_none()
        if row is not None:
            return row, False

    candidates = list(
        (
            await db.execute(
                select(Textbook).where(Textbook.normalized_title == identity.normalized_title)
            )
        )
        .scalars()
        .all()
    )
    # 有效 ISBN 是最高优先级。若库内尚无该 ISBN，只允许继续匹配尚未记录
    # ISBN 的旧教材；绝不把两个不同 ISBN 的书因为标题相同而合并。
    if identity.isbn:
        candidates = [item for item in candidates if item.isbn is None]
    exact = [
        item
        for item in candidates
        if normalize_optional_text(item.author) == identity.author
        and normalize_optional_text(item.publisher) == identity.publisher
        and normalize_optional_text(item.edition) == identity.edition
    ]
    if len(exact) == 1:
        return exact[0], False
    if len(exact) > 1:
        return None, True

    # 标题相同但组合身份不完全相等时绝不直接复用。若候选的已提供元数据与
    # 输入明确冲突，可以安全地视为另一版教材；若只是任一侧字段缺失，则无法
    # 判断是否为同一本书，必须进入人工消歧，不能借“唯一标题”静默合并。
    provided = {
        "author": identity.author,
        "publisher": identity.publisher,
        "edition": identity.edition,
    }
    potentially_same = [
        candidate
        for candidate in candidates
        if not any(
            value
            and normalize_optional_text(getattr(candidate, field))
            and normalize_optional_text(getattr(candidate, field)) != value
            for field, value in provided.items()
        )
    ]
    if potentially_same:
        return None, True
    return None, False


def _inline_values(inline: Any) -> dict[str, str | None]:
    def field(name: str) -> str | None:
        if isinstance(inline, dict):
            return inline.get(name)
        return getattr(inline, name, None)

    title = field("title")
    if not isinstance(title, str) or not title.strip():
        raise Conflict("教材标题不能为空")
    return {
        "title": title.strip(),
        "isbn": field("isbn"),
        "author": field("author"),
        "publisher": field("publisher"),
        "edition": field("edition"),
    }
