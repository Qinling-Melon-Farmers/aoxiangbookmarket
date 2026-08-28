"""出售信息：发布 / 列表 / 详情 / 修改 / 图片上传。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep, get_current_user, require_active_user, require_user
from app.core.config import Settings, get_settings
from app.core.errors import NotFound
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import Page, hide_contact
from app.schemas.listing import (
    ListingCreateIn,
    ListingImageOut,
    ListingOut,
    ListingUpdateIn,
)
from app.services import listing_service

router = APIRouter(prefix="/listings", tags=["出售信息"])


def _serialize(listing, show_contact: bool) -> ListingOut:
    out = ListingOut.model_validate(listing)
    out.seller = hide_contact(listing.seller, out.seller, show=show_contact)
    return out


@router.get("", response_model=Page[ListingOut])
async def list_listings(
    page: PageParamsDep,
    textbook_id: int | None = None,
    course_id: int | None = None,
    college_id: int | None = None,
    status: str | None = Query(default="在售", description="缺省只看在售；传空串查看全部状态"),
    sort: Literal["newest", "price_asc", "price_desc"] = "newest",
    user: User | None = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Page[ListingOut]:
    items, total = await listing_service.list_listings(
        db,
        textbook_id=textbook_id,
        course_id=course_id,
        college_id=college_id,
        status=status or None,
        sort=sort,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[_serialize(i, user is not None) for i in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/mine", response_model=Page[ListingOut])
async def my_listings(
    page: PageParamsDep,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> Page[ListingOut]:
    items, total = await listing_service.list_listings(
        db, seller_id=user.id, status=None, limit=page.limit, offset=page.offset
    )
    return Page(items=[_serialize(i, True) for i in items], total=total,
                limit=page.limit, offset=page.offset)


@router.post("", response_model=ListingOut)
async def create_listing(
    data: ListingCreateIn,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> ListingOut:
    listing = await listing_service.create_listing(db, user, data)
    return _serialize(listing, True)


@router.get("/{listing_id}", response_model=ListingOut)
async def get_listing(
    listing_id: int,
    user: User | None = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ListingOut:
    listing = await listing_service.get_listing(db, listing_id)
    if listing is None:
        raise NotFound("出售信息不存在")
    await listing_service.bump_views(db, listing.id)
    listing = await listing_service.get_listing(db, listing_id)
    return _serialize(listing, user is not None)


@router.patch("/{listing_id}", response_model=ListingOut)
async def update_listing(
    listing_id: int,
    data: ListingUpdateIn,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> ListingOut:
    listing = await listing_service.get_listing(db, listing_id)
    if listing is None:
        raise NotFound("出售信息不存在")
    updated = await listing_service.update_listing(db, user, listing, data)
    return _serialize(updated, True)


@router.post("/{listing_id}/images", response_model=ListingImageOut)
async def upload_image(
    listing_id: int,
    file: Annotated[UploadFile, File(description="书籍照片，jpg/png/webp，≤5MB")],
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ListingImageOut:
    listing = await listing_service.get_listing(db, listing_id)
    if listing is None:
        raise NotFound("出售信息不存在")
    content = await file.read()
    image = await listing_service.add_listing_image(
        db, user, listing, file.filename or "", file.content_type, content, settings.upload_dir
    )
    return ListingImageOut.model_validate(image)
