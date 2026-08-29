"""一卡通审核申请与管理端审核路由。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    PageParamsDep,
    require_admin,
    require_verification_status_user,
    require_verification_user,
    verification_upload_rate_limit,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import Page
from app.schemas.verification import (
    VerificationDecisionIn,
    VerificationRequestAdminOut,
    VerificationRequestOut,
)
from app.services import verification_service

router = APIRouter()


@router.post(
    "/verifications/student-card",
    response_model=VerificationRequestOut,
    status_code=status.HTTP_201_CREATED,
    tags=["认证"],
    dependencies=[Depends(verification_upload_rate_limit)],
)
async def submit_verification_request(
    files: Annotated[list[UploadFile], File()],
    user: User = Depends(require_verification_user),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> VerificationRequestOut:
    return await verification_service.create_request(db, settings, user, files)


@router.get(
    "/verifications/me",
    response_model=VerificationRequestOut,
    tags=["认证"],
)
async def my_verification_request(
    user: User = Depends(require_verification_status_user),
    db: AsyncSession = Depends(get_db),
) -> VerificationRequestOut:
    return await verification_service.get_latest_for_user(db, user)


@router.get(
    "/admin/verifications",
    response_model=Page[VerificationRequestAdminOut],
    tags=["管理端"],
)
async def list_verification_requests(
    page: PageParamsDep,
    status_filter: Literal["待审核", "通过", "拒绝", "已过期"] | None = Query(
        default=None, alias="status"
    ),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> Page[VerificationRequestAdminOut]:
    return await verification_service.list_requests(
        db,
        status=status_filter,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/admin/verifications/{request_id}/materials/{material_id}",
    tags=["管理端"],
)
async def get_verification_material(
    request_id: int,
    material_id: int,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Response:
    content, media_type = await verification_service.read_material(
        db,
        settings,
        request_id=request_id,
        material_id=material_id,
        actor_user_id=admin.id,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post(
    "/admin/verifications/{request_id}/decision",
    response_model=VerificationRequestAdminOut,
    tags=["管理端"],
)
async def decide_verification_request(
    request_id: int,
    data: VerificationDecisionIn,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> VerificationRequestAdminOut:
    return await verification_service.decide_request(
        db,
        settings,
        request_id=request_id,
        admin=admin,
        decision=data.decision,
        reason=data.reason,
    )
