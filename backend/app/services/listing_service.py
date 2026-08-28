"""出售信息业务逻辑。"""

import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound, PermissionDenied
from app.models.college import College
from app.models.course import Course, Textbook
from app.models.enums import ON_SALE
from app.models.listing import Listing, ListingImage
from app.models.user import User

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5MB


async def resolve_textbook(db: AsyncSession, data: Any) -> Textbook:
    """textbook_id 直接引用；否则按标题精确去重后内联创建。"""
    if data.textbook_id is not None:
        textbook = await db.get(Textbook, data.textbook_id)
        if textbook is None:
            raise NotFound("教材不存在")
        return textbook
    title = data.textbook.title.strip()
    existing = (
        await db.execute(select(Textbook).where(func.lower(Textbook.title) == title.lower()))
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    textbook = Textbook(
        title=title,
        isbn=data.textbook.isbn,
        author=data.textbook.author,
        publisher=data.textbook.publisher,
        edition=data.textbook.edition,
    )
    db.add(textbook)
    await db.flush()
    return textbook


async def create_listing(db: AsyncSession, seller: User, data: Any) -> Listing:
    textbook = await resolve_textbook(db, data)

    course = None
    if data.course_id is not None:
        course = await db.get(Course, data.course_id)
        if course is None:
            raise NotFound("课程不存在")

    college_id = data.college_id or seller.college_id
    if college_id is not None:
        college = await db.get(College, college_id)
        if college is None:
            raise NotFound("学院不存在")

    listing = Listing(
        seller_id=seller.id,
        textbook_id=textbook.id,
        course_id=data.course_id,
        college_id=college_id,
        price_fen=data.price_fen,
        condition=data.condition,
        delivery=data.delivery,
        pickup_location=data.pickup_location,
        description=data.description,
        status=ON_SALE,
    )
    db.add(listing)
    await db.commit()
    return await get_listing(db, listing.id)


async def get_listing(db: AsyncSession, listing_id: int) -> Listing | None:
    return (await db.execute(select(Listing).where(Listing.id == listing_id))).scalar_one_or_none()


async def bump_views(db: AsyncSession, listing_id: int) -> None:
    await db.execute(
        update(Listing).where(Listing.id == listing_id).values(views=Listing.views + 1)
    )
    await db.commit()


async def update_listing(db: AsyncSession, user: User, listing: Listing, data: Any) -> Listing:
    if listing.seller_id != user.id:
        raise PermissionDenied("只能修改自己的出售信息")
    for field in ("price_fen", "condition", "delivery", "pickup_location", "description", "status"):
        value = getattr(data, field)
        if value is not None:
            setattr(listing, field, value)
    await db.commit()
    return await get_listing(db, listing.id)


async def list_listings(
    db: AsyncSession,
    *,
    textbook_id: int | None = None,
    course_id: int | None = None,
    college_id: int | None = None,
    seller_id: int | None = None,
    status: str | None = ON_SALE,
    sort: str = "newest",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Listing], int]:
    conditions = []
    if textbook_id is not None:
        conditions.append(Listing.textbook_id == textbook_id)
    if course_id is not None:
        conditions.append(Listing.course_id == course_id)
    if college_id is not None:
        conditions.append(Listing.college_id == college_id)
    if seller_id is not None:
        conditions.append(Listing.seller_id == seller_id)
    if status is not None:
        conditions.append(Listing.status == status)

    base = select(Listing).where(*conditions)
    total = (
        await db.execute(select(func.count()).select_from(Listing).where(*conditions))
    ).scalar_one()
    order = {
        "newest": Listing.created_at.desc(),
        "price_asc": Listing.price_fen.asc(),
        "price_desc": Listing.price_fen.desc(),
    }.get(sort, Listing.created_at.desc())
    result = await db.execute(base.order_by(order).limit(limit).offset(offset))
    items = list(result.scalars().unique().all())
    return list(items), total


async def add_listing_image(
    db: AsyncSession, user: User, listing: Listing, filename: str, content_type: str | None,
    content: bytes, upload_dir: str,
) -> ListingImage:
    if listing.seller_id != user.id:
        raise PermissionDenied("只能给自己的出售信息上传图片")
    ext = ALLOWED_IMAGE_TYPES.get(content_type or "")
    if ext is None:
        raise PermissionDenied("仅支持 jpg/png/webp 图片", status_code=422)
    if len(content) > MAX_IMAGE_SIZE:
        raise PermissionDenied("图片不能超过 5MB", status_code=422)

    subdir = Path(upload_dir) / "listings" / str(listing.id)
    subdir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (subdir / name).write_bytes(content)

    image = ListingImage(listing_id=listing.id, path=f"/uploads/listings/{listing.id}/{name}")
    db.add(image)
    await db.commit()
    await db.refresh(image)
    return image
