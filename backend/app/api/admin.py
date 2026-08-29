"""管理端账号查询与封禁。人工审核见 verification 路由。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep, require_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import AdminAuditOut
from app.schemas.common import Page, UserOut
from app.services import admin_audit_service, auth_service

router = APIRouter(prefix="/admin", tags=["管理端"])


@router.get("/audits", response_model=Page[AdminAuditOut])
async def list_admin_audits(
    page: PageParamsDep,
    action: str | None = Query(default=None, max_length=64),
    target_type: str | None = Query(default=None, max_length=32),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> Page[AdminAuditOut]:
    return await admin_audit_service.list_entries(
        db,
        action=action,
        target_type=target_type,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/users", response_model=Page[UserOut])
async def list_users(
    page: PageParamsDep,
    status: str | None = Query(default=None, description="待验证/正常/封禁"),
    q: str | None = Query(default=None, description="学号/昵称/邮箱模糊"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> Page[UserOut]:
    return await auth_service.list_users(
        db, status=status, query=q, limit=page.limit, offset=page.offset
    )


@router.post("/users/{user_id}/ban", response_model=UserOut)
async def ban_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    user = await auth_service.ban_user(db, target_id=user_id, admin_id=admin.id)
    return UserOut.model_validate(user)
