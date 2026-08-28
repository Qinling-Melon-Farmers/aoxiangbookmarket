"""公共依赖：当前用户、权限门槛、分页参数（复用件）。"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import PermissionDenied, Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.models.enums import USER_ACTIVE
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    if credentials is None:
        return None
    try:
        user_id = decode_token(credentials.credentials, settings.secret_key, "access")
    except Exception:
        return None
    return await db.get(User, user_id)


async def require_user(user: User | None = Depends(get_current_user)) -> User:
    if user is None:
        raise Unauthorized("未登录或登录已过期")
    return user


async def require_active_user(user: User = Depends(require_user)) -> User:
    if user.status != USER_ACTIVE:
        raise PermissionDenied(f"账号状态为「{user.status}」，暂不能执行该操作")
    return user


async def require_admin(user: User = Depends(require_user)) -> User:
    if not user.is_admin:
        raise PermissionDenied("需要管理员权限")
    return user


# --- 分页复用件：所有列表接口共用同一组 limit/offset 语义 ---

@dataclass
class PageParams:
    limit: int
    offset: int


def page_params(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> PageParams:
    return PageParams(limit=limit, offset=offset)


PageParamsDep = Annotated[PageParams, Depends(page_params)]
