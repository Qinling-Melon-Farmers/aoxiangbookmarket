"""出售信息：发布、公开检索、本人管理与安全图片上传。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    PageParamsDep,
    get_current_user,
    ip_rate_limit,
    require_active_user,
)
from app.core.config import Settings, get_settings
from app.core.errors import NotFound
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import Page
from app.schemas.listing import ListingCreateIn, ListingImageOut, ListingOut, ListingUpdateIn
from app.services import listing_service

router = APIRouter(prefix="/listings", tags=["出售信息"])
search_rate_limit = ip_rate_limit("search", "search_rate_limit")


def _serialize(
    listing,
    *,
    show_contact: bool,
    catalog_relation: bool,
) -> ListingOut:
    out = ListingOut.model_validate(listing)
    if not show_contact:
        out.seller.contact = None
    out.contact_visible = show_contact
    out.catalog_relation = catalog_relation
    return out


@router.get("", response_model=Page[ListingOut], dependencies=[Depends(search_rate_limit)])
async def list_listings(
    page: PageParamsDep,
    textbook_id: int | None = Query(default=None, ge=1),
    course_id: int | None = Query(default=None, ge=1),
    college_id: int | None = Query(default=None, ge=1),
    grade: int | None = Query(default=None, ge=2015, le=2100),
    min_price_fen: int | None = Query(default=None, ge=0),
    max_price_fen: int | None = Query(default=None, ge=0),
    sort: Literal["newest", "price_asc", "price_desc"] = "newest",
    db: AsyncSession = Depends(get_db),
) -> Page[ListingOut]:
    items, total = await listing_service.list_listings(
        db,
        textbook_id=textbook_id,
        course_id=course_id,
        college_id=college_id,
        grade=grade,
        min_price_fen=min_price_fen,
        max_price_fen=max_price_fen,
        status="在售",
        sort=sort,
        limit=page.limit,
        offset=page.offset,
    )
    relations = await listing_service.catalog_relation_pairs(db, items)
    return Page(
        items=[
            _serialize(
                item,
                show_contact=False,
                catalog_relation=(item.course_id, item.textbook_id) in relations,
            )
            for item in items
        ],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/mine", response_model=Page[ListingOut])
async def my_listings(
    page: PageParamsDep,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Page[ListingOut]:
    items, total = await listing_service.list_listings(
        db, seller_id=user.id, status=None, limit=page.limit, offset=page.offset
    )
    relations = await listing_service.catalog_relation_pairs(db, items)
    return Page(
        items=[
            _serialize(
                item,
                show_contact=True,
                catalog_relation=(item.course_id, item.textbook_id) in relations,
            )
            for item in items
        ],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("", response_model=ListingOut)
async def create_listing(
    data: ListingCreateIn,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> ListingOut:
    listing = await listing_service.create_listing(db, user, data)
    return _serialize(
        listing,
        show_contact=True,
        catalog_relation=await listing_service.is_catalog_relation(db, listing),
    )


@router.get("/{listing_id}", response_model=ListingOut)
async def get_listing(
    listing_id: int,
    user: User | None = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ListingOut:
    listing = await listing_service.require_listing(db, listing_id)
    if not await listing_service.can_view_listing(db, listing, user):
        raise NotFound("出售信息不存在")
    await listing_service.bump_views(db, listing.id)
    listing = await listing_service.require_listing(db, listing_id)
    show_contact = await listing_service.can_view_contact(db, listing, user)
    return _serialize(
        listing,
        show_contact=show_contact,
        catalog_relation=await listing_service.is_catalog_relation(db, listing),
    )


@router.patch("/{listing_id}", response_model=ListingOut)
async def update_listing(
    listing_id: int,
    data: ListingUpdateIn,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> ListingOut:
    listing = await listing_service.require_listing(db, listing_id)
    updated = await listing_service.update_listing(db, user, listing, data)
    return _serialize(
        updated,
        show_contact=True,
        catalog_relation=await listing_service.is_catalog_relation(db, updated),
    )


@router.post("/{listing_id}/images", response_model=ListingImageOut)
async def upload_image(
    listing_id: int,
    file: Annotated[UploadFile, File(description="书籍照片，JPEG/PNG/WebP，单张不超过5MB")],
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ListingImageOut:
    listing = await listing_service.require_listing(db, listing_id)
    image = await listing_service.add_listing_image(db, user, listing, file, settings)
    return ListingImageOut.model_validate(image)
