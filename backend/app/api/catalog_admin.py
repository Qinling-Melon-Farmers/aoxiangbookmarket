"""管理端商品与课程目录治理。"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep, require_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import (
    AliasOut,
    CourseAliasIn,
    CourseRevisionIn,
    ListingModerationIn,
    TextbookAliasIn,
    TextbookRevisionIn,
)
from app.schemas.common import Page
from app.schemas.listing import CourseBriefOut, ListingOut, TextbookOut
from app.services import admin_catalog_service, listing_service

router = APIRouter(prefix="/admin", tags=["管理端"])


@router.patch("/listings/{listing_id}/status", response_model=ListingOut)
async def moderate_listing(
    listing_id: int,
    data: ListingModerationIn,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> ListingOut:
    listing = await listing_service.moderate_listing(
        db,
        listing_id,
        status=data.status,
        actor_user_id=admin.id,
        reason=data.reason,
    )
    result = ListingOut.model_validate(listing)
    result.contact_visible = True
    result.catalog_relation = await listing_service.is_catalog_relation(db, listing)
    return result


@router.get("/courses/{course_id}", response_model=CourseBriefOut)
async def get_course(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> CourseBriefOut:
    return CourseBriefOut.model_validate(await admin_catalog_service.get_course(db, course_id))


@router.patch("/courses/{course_id}", response_model=CourseBriefOut)
async def revise_course(
    course_id: int,
    data: CourseRevisionIn,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> CourseBriefOut:
    return CourseBriefOut.model_validate(
        await admin_catalog_service.revise_course(db, course_id, data, actor_user_id=admin.id)
    )


@router.get("/courses/{course_id}/aliases", response_model=Page[AliasOut])
async def list_course_aliases(
    course_id: int,
    page: PageParamsDep,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> Page[AliasOut]:
    aliases, total = await admin_catalog_service.list_course_aliases(
        db, course_id, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[AliasOut.model_validate(alias, from_attributes=True) for alias in aliases],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "/courses/{course_id}/aliases",
    response_model=AliasOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_course_alias(
    course_id: int,
    data: CourseAliasIn,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AliasOut:
    return AliasOut.model_validate(
        await admin_catalog_service.add_course_alias(
            db, course_id, data.alias, actor_user_id=admin.id
        ),
        from_attributes=True,
    )


@router.delete(
    "/courses/{course_id}/aliases/{alias_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_course_alias(
    course_id: int,
    alias_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Response:
    await admin_catalog_service.delete_course_alias(db, course_id, alias_id, actor_user_id=admin.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/textbooks/{textbook_id}", response_model=TextbookOut)
async def get_textbook(
    textbook_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> TextbookOut:
    return TextbookOut.model_validate(await admin_catalog_service.get_textbook(db, textbook_id))


@router.patch("/textbooks/{textbook_id}", response_model=TextbookOut)
async def revise_textbook(
    textbook_id: int,
    data: TextbookRevisionIn,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> TextbookOut:
    return TextbookOut.model_validate(
        await admin_catalog_service.revise_textbook(db, textbook_id, data, actor_user_id=admin.id)
    )


@router.get("/textbooks/{textbook_id}/aliases", response_model=Page[AliasOut])
async def list_textbook_aliases(
    textbook_id: int,
    page: PageParamsDep,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> Page[AliasOut]:
    aliases, total = await admin_catalog_service.list_textbook_aliases(
        db, textbook_id, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[AliasOut.model_validate(alias, from_attributes=True) for alias in aliases],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "/textbooks/{textbook_id}/aliases",
    response_model=AliasOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_textbook_alias(
    textbook_id: int,
    data: TextbookAliasIn,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AliasOut:
    return AliasOut.model_validate(
        await admin_catalog_service.add_textbook_alias(
            db, textbook_id, data.alias, actor_user_id=admin.id
        ),
        from_attributes=True,
    )


@router.delete(
    "/textbooks/{textbook_id}/aliases/{alias_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_textbook_alias(
    textbook_id: int,
    alias_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Response:
    await admin_catalog_service.delete_textbook_alias(
        db, textbook_id, alias_id, actor_user_id=admin.id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
