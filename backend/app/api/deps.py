"""公共依赖：当前用户、权限门槛、分页参数（复用件）。"""

import re
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import PermissionDenied, RateLimited, Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.models.enums import USER_ACTIVE, USER_PENDING
from app.models.user import User
from app.services.auth_service import ensure_pending_account_current
from app.services.kv import build_kv

bearer_scheme = HTTPBearer(auto_error=False)


def _normalize_ip(value: str) -> str | None:
    try:
        return str(ip_address(value.strip()))
    except ValueError:
        return None


def _resolve_client_ip(request: Request, settings: Settings) -> str | None:
    direct = request.client.host if request.client else None
    normalized_direct = _normalize_ip(direct) if direct else None
    trusted_proxies = {
        normalized
        for value in settings.trusted_proxy_ip_set
        if (normalized := _normalize_ip(value)) is not None
    }
    if normalized_direct in trusted_proxies:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            forwarded_chain = [_normalize_ip(value) for value in forwarded.split(",")]
            # 任何非法片段都使整条转发链失去可信度，避免跳过伪造值后误判来源。
            if all(value is not None for value in forwarded_chain):
                full_chain = [*forwarded_chain, normalized_direct]
                # 从与应用直连的一端向左剥离可信代理；第一个非可信地址才是客户端。
                for candidate in reversed(full_chain):
                    if candidate not in trusted_proxies:
                        return candidate
                return full_chain[0]
    return normalized_direct or direct


def client_ip(request: Request, settings: Settings = Depends(get_settings)) -> str | None:
    return _resolve_client_ip(request, settings)


def _parse_rate(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)/(?:([1-9]\d*))?(second|minute|hour|day)s?", value)
    if not match:
        raise RuntimeError(f"无效限流配置：{value}")
    limit = int(match.group(1))
    amount = int(match.group(2) or "1")
    unit_seconds = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}
    return limit, amount * unit_seconds[match.group(3)]


def ip_rate_limit(bucket: str, setting_name: str):
    """生成基于 IP 的 Redis/内存限流依赖。"""

    async def enforce(
        request: Request,
        settings: Settings = Depends(get_settings),
    ) -> None:
        limit, window = _parse_rate(getattr(settings, setting_name))
        address = _resolve_client_ip(request, settings) or "unknown"
        count = await build_kv(settings.redis_url).incr(f"http-rate:{bucket}:ip:{address}", window)
        if count > limit:
            raise RateLimited("请求过于频繁，请稍后再试")

    return enforce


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
    user = await db.get(User, user_id)
    if user is None or user.status != USER_ACTIVE:
        return None
    return user


async def require_verification_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> User:
    """只接受待验证会话令牌，不赋予任何业务区权限。"""
    if credentials is None:
        raise Unauthorized("缺少待验证会话")
    try:
        user_id = decode_token(credentials.credentials, settings.secret_key, "verification")
    except Exception as exc:
        raise Unauthorized("待验证会话无效或已过期") from exc
    user = await db.get(User, user_id)
    if user is None or user.status != USER_PENDING:
        raise PermissionDenied("账号当前不能继续认证")
    ensure_pending_account_current(user)
    return user


async def require_verification_status_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> User:
    """审核状态查询专用令牌：待验证和审核通过后均可用。"""
    if credentials is None:
        raise Unauthorized("缺少待验证会话")
    try:
        user_id = decode_token(credentials.credentials, settings.secret_key, "verification")
    except Exception as exc:
        raise Unauthorized("待验证会话无效或已过期") from exc
    user = await db.get(User, user_id)
    if user is None:
        raise Unauthorized("待验证会话无效或已过期")
    if user.status not in {USER_PENDING, USER_ACTIVE}:
        raise PermissionDenied("账号当前不能查看审核状态")
    if user.status == USER_PENDING:
        ensure_pending_account_current(user)
    return user


async def require_profile_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> User:
    """本人资料允许正常业务会话或受限待验证会话访问。"""
    if credentials is None:
        raise Unauthorized("未登录或登录已过期")
    token = credentials.credentials
    for token_type, allowed_status in (
        ("access", USER_ACTIVE),
        ("verification", USER_PENDING),
    ):
        try:
            user_id = decode_token(token, settings.secret_key, token_type)
        except Exception:
            continue
        user = await db.get(User, user_id)
        if user is not None and user.status == allowed_status:
            if allowed_status == USER_PENDING:
                ensure_pending_account_current(user)
            return user
    raise Unauthorized("未登录或账号不可用")


async def require_user(user: User | None = Depends(get_current_user)) -> User:
    if user is None:
        raise Unauthorized("未登录或登录已过期")
    return user


async def require_active_user(user: User = Depends(require_user)) -> User:
    return user


async def require_admin(user: User = Depends(require_active_user)) -> User:
    if not user.is_admin:
        raise PermissionDenied("需要管理员权限")
    return user


async def message_rate_limit(
    user: User = Depends(require_active_user),
    settings: Settings = Depends(get_settings),
) -> None:
    limit, window = _parse_rate(settings.message_rate_limit)
    count = await build_kv(settings.redis_url).incr(f"http-rate:message:user:{user.id}", window)
    if count > limit:
        raise RateLimited("留言过于频繁，请稍后再试")


async def verification_upload_rate_limit(
    user: User = Depends(require_verification_user),
    settings: Settings = Depends(get_settings),
) -> None:
    limit, window = _parse_rate(settings.verification_upload_rate_limit)
    count = await build_kv(settings.redis_url).incr(
        f"http-rate:verification-upload:user:{user.id}", window
    )
    if count > limit:
        raise RateLimited("审核材料提交过于频繁，请明日再试")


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
