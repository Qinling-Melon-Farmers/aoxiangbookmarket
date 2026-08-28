"""管理端：用户审核与封禁（人工审核兜底见 AGENTS.md §5.3）。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.errors import Conflict, NotFound
from app.db.session import get_db
from app.models.enums import USER_ACTIVE, USER_BANNED
from app.models.user import User
from app.schemas.common import UserOut

router = APIRouter(prefix="/admin", tags=["管理端"])


@router.get("/users", response_model=list[UserOut])
async def list_users(
    status: str | None = Query(default=None, description="待验证/正常/封禁"),
    q: str | None = Query(default=None, description="学号/姓名/邮箱模糊"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[UserOut]:
    stmt = select(User).limit(limit)
    if status:
        stmt = stmt.where(User.status == status)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            (User.student_id.ilike(pattern))
            | (User.real_name.ilike(pattern))
            | (User.email.ilike(pattern))
        )
    result = await db.execute(stmt.order_by(User.created_at.desc()))
    return [UserOut.model_validate(u) for u in result.scalars().unique()]


@router.post("/users/{user_id}/activate", response_model=UserOut)
async def activate_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> UserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFound("用户不存在")
    user.status = USER_ACTIVE
    await db.commit()
    return UserOut.model_validate(user)


@router.post("/users/{user_id}/ban", response_model=UserOut)
async def ban_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFound("用户不存在")
    if user.id == admin.id:
        raise Conflict("不能封禁自己")
    user.status = USER_BANNED
    await db.commit()
    return UserOut.model_validate(user)
