"""出售信息业务逻辑。"""

import asyncio
import os
import uuid
import warnings
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound, PermissionDenied
from app.models.course import Course
from app.models.enums import ON_SALE, USER_ACTIVE
from app.models.listing import Listing, ListingImage
from app.models.message import Message
from app.models.user import User
from app.services import admin_audit_service
from app.services.textbook_service import resolve_or_create

ALLOWED_IMAGE_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


async def create_listing(db: AsyncSession, seller: User, data: Any) -> Listing:
    textbook = await resolve_or_create(db, textbook_id=data.textbook_id, inline=data.textbook)
    if data.course_id is not None and await db.get(Course, data.course_id) is None:
        raise NotFound("课程不存在")

    listing = Listing(
        seller_id=seller.id,
        textbook_id=textbook.id,
        course_id=data.course_id,
        college_id=seller.college_id,
        price_fen=data.price_fen,
        condition=data.condition,
        delivery=data.delivery,
        handoff_location=data.handoff_location,
        description=data.description,
        status=ON_SALE,
    )
    db.add(listing)
    await db.commit()
    return await require_listing(db, listing.id)


async def get_listing(db: AsyncSession, listing_id: int) -> Listing | None:
    return (await db.execute(select(Listing).where(Listing.id == listing_id))).scalar_one_or_none()


async def require_listing(db: AsyncSession, listing_id: int) -> Listing:
    listing = await get_listing(db, listing_id)
    if listing is None:
        raise NotFound("出售信息不存在")
    return listing


async def has_conversation(
    db: AsyncSession, *, listing_id: int, user_id: int, seller_id: int
) -> bool:
    if user_id == seller_id:
        return True
    condition = or_(
        and_(Message.from_user_id == user_id, Message.to_user_id == seller_id),
        and_(Message.from_user_id == seller_id, Message.to_user_id == user_id),
    )
    result = await db.execute(
        select(Message.id).where(Message.listing_id == listing_id, condition).limit(1)
    )
    return result.scalar_one_or_none() is not None


async def can_view_listing(db: AsyncSession, listing: Listing, user: User | None) -> bool:
    if listing.status == ON_SALE:
        return True
    if user is None or user.status != USER_ACTIVE:
        return False
    if user.id == listing.seller_id or user.is_admin:
        return True
    if listing.status == "已下架":
        return False
    return await has_conversation(
        db, listing_id=listing.id, user_id=user.id, seller_id=listing.seller_id
    )


async def can_view_contact(db: AsyncSession, listing: Listing, user: User | None) -> bool:
    if user is None or user.status != USER_ACTIVE:
        return False
    if user.id == listing.seller_id or user.is_admin:
        return True
    return await has_conversation(
        db, listing_id=listing.id, user_id=user.id, seller_id=listing.seller_id
    )


async def is_catalog_relation(db: AsyncSession, listing: Listing) -> bool:
    if listing.course_id is None:
        return False
    from app.models.course import CourseOffering, OfferingTextbook

    relation = await db.execute(
        select(OfferingTextbook.offering_id)
        .join(CourseOffering, CourseOffering.id == OfferingTextbook.offering_id)
        .where(
            CourseOffering.course_id == listing.course_id,
            OfferingTextbook.textbook_id == listing.textbook_id,
        )
        .limit(1)
    )
    return relation.scalar_one_or_none() is not None


async def catalog_relation_pairs(db: AsyncSession, listings: list[Listing]) -> set[tuple[int, int]]:
    course_ids = {item.course_id for item in listings if item.course_id is not None}
    textbook_ids = {item.textbook_id for item in listings if item.course_id is not None}
    if not course_ids or not textbook_ids:
        return set()
    from app.models.course import CourseOffering, OfferingTextbook

    rows = await db.execute(
        select(CourseOffering.course_id, OfferingTextbook.textbook_id)
        .join(OfferingTextbook, OfferingTextbook.offering_id == CourseOffering.id)
        .where(
            CourseOffering.course_id.in_(course_ids),
            OfferingTextbook.textbook_id.in_(textbook_ids),
        )
    )
    return {(int(course_id), int(textbook_id)) for course_id, textbook_id in rows}


async def bump_views(db: AsyncSession, listing_id: int) -> None:
    await db.execute(
        update(Listing).where(Listing.id == listing_id).values(views=Listing.views + 1)
    )
    await db.commit()


async def update_listing(db: AsyncSession, user: User, listing: Listing, data: Any) -> Listing:
    current = (
        await db.execute(
            select(Listing)
            .where(Listing.id == listing.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if current is None:
        raise NotFound("出售信息不存在")
    if current.seller_id != user.id:
        raise PermissionDenied("只能修改自己的出售信息")
    if current.status == "已下架" and data.status is not None:
        raise PermissionDenied("管理员下架的出售信息不能由卖家恢复状态")
    for field in (
        "price_fen",
        "condition",
        "delivery",
        "handoff_location",
        "description",
        "status",
    ):
        value = getattr(data, field)
        if value is not None:
            setattr(current, field, value)
    await db.commit()
    return await require_listing(db, current.id)


async def moderate_listing(
    db: AsyncSession,
    listing_id: int,
    *,
    status: str,
    actor_user_id: int,
    reason: str | None,
) -> Listing:
    listing = (
        await db.execute(
            select(Listing)
            .where(Listing.id == listing_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if listing is None:
        raise NotFound("出售信息不存在")
    listing.status = status
    admin_audit_service.add_entry(
        db,
        actor_user_id=actor_user_id,
        action="listing.status_changed",
        target_type="listing",
        target_id=listing.id,
        reason=reason,
    )
    await db.commit()
    return await require_listing(db, listing.id)


async def list_listings(
    db: AsyncSession,
    *,
    textbook_id: int | None = None,
    course_id: int | None = None,
    college_id: int | None = None,
    grade: int | None = None,
    min_price_fen: int | None = None,
    max_price_fen: int | None = None,
    seller_id: int | None = None,
    status: str | None = ON_SALE,
    sort: str = "newest",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Listing], int]:
    if min_price_fen is not None and max_price_fen is not None and min_price_fen > max_price_fen:
        raise Conflict("最低价格不能高于最高价格", status_code=422)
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
    if min_price_fen is not None:
        conditions.append(Listing.price_fen >= min_price_fen)
    if max_price_fen is not None:
        conditions.append(Listing.price_fen <= max_price_fen)

    base = select(Listing)
    count = select(func.count()).select_from(Listing)
    if grade is not None:
        base = base.join(User, User.id == Listing.seller_id)
        count = count.join(User, User.id == Listing.seller_id)
        conditions.append(User.grade == grade)

    total = (await db.execute(count.where(*conditions))).scalar_one()
    order = {
        "newest": (Listing.created_at.desc(), Listing.id.desc()),
        "price_asc": (Listing.price_fen.asc(), Listing.id.asc()),
        "price_desc": (Listing.price_fen.desc(), Listing.id.desc()),
    }.get(sort, (Listing.created_at.desc(), Listing.id.desc()))
    result = await db.execute(base.where(*conditions).order_by(*order).limit(limit).offset(offset))
    return list(result.scalars().unique().all()), total


def _decode_and_reencode_image(content: bytes, *, max_pixels: int) -> tuple[bytes, str]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as probe:
                image_format = (probe.format or "").upper()
                if image_format not in ALLOWED_IMAGE_FORMATS:
                    raise PermissionDenied("仅支持 JPEG、PNG、WebP 图片", status_code=422)
                if probe.width * probe.height > max_pixels:
                    raise PermissionDenied("图片像素尺寸过大", status_code=422)
                probe.verify()
            with Image.open(BytesIO(content)) as source:
                image = ImageOps.exif_transpose(source)
                source.load()
                image.load()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise PermissionDenied("文件不是有效图片", status_code=422) from exc

    output = BytesIO()
    if image_format == "JPEG":
        image = image.convert("RGB")
    elif image_format == "PNG":
        if image.mode not in {"RGB", "RGBA"}:
            image = image.convert("RGBA" if "transparency" in image.info else "RGB")
    else:
        if image.mode not in {"RGB", "RGBA"}:
            image = image.convert("RGB")
    # Pillow 会从 image.info 自动回写 ICC 等元数据；显式清空后再编码。
    image.info.clear()
    if image_format == "JPEG":
        image.save(output, format="JPEG", quality=90, optimize=True)
    elif image_format == "PNG":
        image.save(output, format="PNG", optimize=True)
    else:
        image.save(output, format="WEBP", quality=90, method=4)
    return output.getvalue(), ALLOWED_IMAGE_FORMATS[image_format]


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise PermissionDenied("图片不能超过 5MB", status_code=422)
        chunks.append(chunk)
    return b"".join(chunks)


async def add_listing_image(
    db: AsyncSession,
    user: User,
    listing: Listing,
    file: UploadFile,
    settings: Settings,
) -> ListingImage:
    if listing.seller_id != user.id:
        raise PermissionDenied("只能给自己的出售信息上传图片")
    # PostgreSQL 下锁定商品行，使“最多 9 张”和 sort 分配在并发请求间串行。
    await db.execute(select(Listing.id).where(Listing.id == listing.id).with_for_update())
    existing = (
        await db.execute(
            select(func.count(), func.max(ListingImage.sort)).where(
                ListingImage.listing_id == listing.id
            )
        )
    ).one()
    count, max_sort = int(existing[0]), existing[1]
    if count >= settings.listing_image_max_files:
        raise Conflict(f"每条出售信息最多上传 {settings.listing_image_max_files} 张图片")

    content = await _read_limited(file, settings.listing_image_max_file_bytes)
    encoded, extension = await asyncio.to_thread(
        _decode_and_reencode_image, content, max_pixels=settings.image_max_pixels
    )
    if len(encoded) > settings.listing_image_max_file_bytes:
        raise PermissionDenied("图片重新编码后仍超过大小限制", status_code=422)
    subdir = Path(settings.upload_dir).resolve() / "listings" / str(listing.id)
    try:
        await asyncio.to_thread(subdir.mkdir, parents=True, exist_ok=True)
    except OSError as exc:
        raise AppError("图片存储暂不可用", code="storage_unavailable", status_code=503) from exc
    name = f"{uuid.uuid4().hex}{extension}"
    final_path = subdir / name
    temp_path = subdir / f".{name}.tmp"

    def _atomic_write() -> None:
        try:
            temp_path.write_bytes(encoded)
            os.replace(temp_path, final_path)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise

    try:
        await asyncio.to_thread(_atomic_write)
    except OSError as exc:
        raise AppError("图片存储暂不可用", code="storage_unavailable", status_code=503) from exc
    image = ListingImage(
        listing_id=listing.id,
        path=f"/uploads/listings/{listing.id}/{name}",
        sort=int(max_sort if max_sort is not None else -1) + 1,
    )
    db.add(image)
    try:
        await db.commit()
        await db.refresh(image)
    except Exception:
        await db.rollback()
        await asyncio.to_thread(final_path.unlink, missing_ok=True)
        raise
    return image
