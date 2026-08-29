"""账号注册、验证码和会话签发业务。"""

import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import (
    Conflict,
    DomainNotAllowed,
    InvalidCode,
    NotFound,
    PermissionDenied,
    Unauthorized,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    create_verification_token,
    hash_code,
    hash_password,
    verify_password,
)
from app.models.auth_code import AuthCode
from app.models.college import College
from app.models.enums import USER_ACTIVE, USER_BANNED, USER_PENDING
from app.models.user import User
from app.schemas.auth import TokenOut, VerificationSessionOut
from app.schemas.common import Page, UserOut
from app.services import admin_audit_service
from app.services.kv import KV

STUDENT_ID_PATTERN = re.compile(r"^\d{6,15}$")
PENDING_ACCOUNT_LIFETIME = timedelta(days=30)
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def is_pending_account_expired(user: User, *, now: datetime | None = None) -> bool:
    """待验证账号自创建起满 30 日即不可再激活。"""
    if user.status != USER_PENDING or user.created_at is None:
        return False
    current = _as_utc(now) if now is not None else _utcnow()
    return _as_utc(user.created_at) <= current - PENDING_ACCOUNT_LIFETIME


def ensure_pending_account_current(user: User) -> None:
    if is_pending_account_expired(user):
        raise PermissionDenied(
            "待验证账号已过期，请重新注册",
            code="verification_expired",
            status_code=410,
        )


def normalize_email(email: str) -> str:
    return email.strip().casefold()


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def generate_code() -> str:
    """使用密码学安全随机源生成六位验证码。"""
    return f"{secrets.randbelow(1_000_000):06d}"


def generate_nickname() -> str:
    return f"用户{secrets.randbelow(100_000_000):08d}"


def validate_campus_email(settings: Settings, campus_email: str) -> str:
    normalized = normalize_email(campus_email)
    if not any(normalized.endswith(suffix) for suffix in settings.campus_suffixes):
        allowed = "、".join(settings.campus_suffixes)
        raise DomainNotAllowed(f"仅支持校园邮箱注册（{allowed}）")
    return normalized


def require_owned_email_verification(user: User, settings: Settings, campus_email: str) -> str:
    normalized = validate_campus_email(settings, campus_email)
    if (
        user.status != USER_PENDING
        or user.verification_method != "email"
        or user.campus_email != normalized
    ):
        raise PermissionDenied("待验证会话与校园邮箱不匹配")
    return normalized


async def issue_code(
    db: AsyncSession,
    kv: KV,
    settings: Settings,
    *,
    campus_email: str,
    ip: str | None,
    purpose: str = "register",
) -> str:
    """并发安全地限流、废弃旧码并签发一个新验证码。"""
    campus_email = validate_campus_email(settings, campus_email)
    interval_key = f"code:intvl:{campus_email}"
    if not await kv.set_if_absent(interval_key, "1", settings.code_resend_interval_seconds):
        raise PermissionDenied("发送太频繁，请稍后再试", code="rate_limited", status_code=429)
    daily = await kv.incr(f"code:daily:{campus_email}", 86400)
    if daily > settings.code_daily_limit:
        raise PermissionDenied("今日发送次数已达上限", code="rate_limited", status_code=429)

    code = generate_code()
    await db.execute(
        update(AuthCode)
        .where(
            AuthCode.campus_email == campus_email,
            AuthCode.purpose == purpose,
            AuthCode.used.is_(False),
        )
        .values(used=True)
    )
    db.add(
        AuthCode(
            campus_email=campus_email,
            code_hash=hash_code(code, settings.secret_key),
            purpose=purpose,
            expires_at=_utcnow() + timedelta(seconds=settings.code_expire_seconds),
            ip=ip,
        )
    )
    await db.commit()
    return code


async def _verify_code_locked(
    db: AsyncSession,
    settings: Settings,
    *,
    campus_email: str,
    code: str,
    purpose: str,
) -> None:
    now = _utcnow()
    result = await db.execute(
        select(AuthCode)
        .where(
            AuthCode.campus_email == campus_email,
            AuthCode.purpose == purpose,
            AuthCode.used.is_(False),
        )
        .order_by(AuthCode.created_at.desc(), AuthCode.id.desc())
        .limit(1)
        .with_for_update()
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise InvalidCode("验证码错误或已过期")
    if _as_utc(record.expires_at) < now or record.error_count >= settings.code_max_verify_errors:
        record.used = True
        await db.commit()
        raise InvalidCode("验证码错误或已过期")
    candidate = hash_code(code, settings.secret_key)
    if not hmac.compare_digest(record.code_hash, candidate):
        record.error_count += 1
        if record.error_count >= settings.code_max_verify_errors:
            record.used = True
        await db.commit()
        raise InvalidCode("验证码错误或已过期")
    record.used = True


async def verify_email_and_activate(
    db: AsyncSession,
    settings: Settings,
    *,
    session_user: User,
    campus_email: str,
    code: str,
) -> User:
    campus_email = require_owned_email_verification(session_user, settings, campus_email)
    result = await db.execute(
        select(User)
        .where(User.id == session_user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    user = result.scalar_one_or_none()
    if (
        user is None
        or user.verification_method != "email"
        or user.status != USER_PENDING
        or user.campus_email != campus_email
    ):
        raise InvalidCode("验证码错误或已过期")
    ensure_pending_account_current(user)
    await _verify_code_locked(
        db,
        settings,
        campus_email=campus_email,
        code=code,
        purpose="register",
    )
    user.status = USER_ACTIVE
    await db.commit()
    return await get_user(db, user.id)


async def register_user(db: AsyncSession, settings: Settings, data: object) -> User:
    student_id = str(data.student_id).strip()
    if not STUDENT_ID_PATTERN.fullmatch(student_id):
        raise Conflict("注册信息无效", code="invalid_registration", status_code=422)

    method = str(data.verification_method)
    raw_email = str(data.campus_email) if data.campus_email is not None else None
    if method == "email":
        if raw_email is None:
            raise Conflict("校园邮箱认证需要填写校园邮箱", status_code=422)
        campus_email = validate_campus_email(settings, raw_email)
    elif method == "campus_card":
        if raw_email is not None:
            raise Conflict("一卡通认证路径不采集邮箱", status_code=422)
        campus_email = None
    else:
        raise Conflict("不支持的认证方式", status_code=422)

    if await db.get(College, data.college_id) is None:
        raise NotFound("学院不存在")

    nickname = _clean_optional(data.nickname) or generate_nickname()
    contact = _clean_optional(data.contact)
    password_hash = hash_password(data.password)
    # 延迟导入避免认证与审核服务的模块初始化环；清理与新账号写入共用当前事务。
    from app.services.verification_service import release_expired_pending_identity

    await release_expired_pending_identity(
        db,
        settings,
        student_id=student_id,
        campus_email=campus_email,
    )
    user = User(
        student_id=student_id,
        nickname=nickname,
        student_type=data.student_type,
        grade=data.grade,
        college_id=data.college_id,
        campus_email=campus_email,
        password_hash=password_hash,
        contact=contact,
        verification_method=method,
        status=USER_PENDING,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        # 不区分学号或邮箱，避免借冲突响应枚举私密账号。
        raise Conflict("注册信息已存在或不可用") from exc
    return await get_user(db, user.id)


async def get_user(db: AsyncSession, user_id: int) -> User:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise NotFound("用户不存在")
    return user


async def login_user(db: AsyncSession, account: str, password: str) -> User:
    normalized = account.strip()
    lowered = normalized.casefold()
    result = await db.execute(
        select(User).where((User.student_id == normalized) | (User.campus_email == lowered))
    )
    user = result.scalar_one_or_none()
    if user is None:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        raise Unauthorized("学号/邮箱或密码错误")
    if not verify_password(password, user.password_hash):
        raise Unauthorized("学号/邮箱或密码错误")
    if user.status == USER_BANNED:
        raise PermissionDenied("账号已被封禁，请联系管理员")
    if user.status == USER_PENDING:
        ensure_pending_account_current(user)
    return user


def issue_business_tokens(user: User, settings: Settings) -> TokenOut:
    if user.status != USER_ACTIVE:
        raise PermissionDenied("账号尚未完成校园成员认证", code="pending_verification")
    return TokenOut(
        access_token=create_access_token(
            user.id, settings.secret_key, settings.access_token_expire_minutes
        ),
        refresh_token=create_refresh_token(
            user.id, settings.secret_key, settings.refresh_token_expire_days
        ),
        user=UserOut.model_validate(user),
    )


def issue_verification_session(user: User, settings: Settings) -> VerificationSessionOut:
    if user.status != USER_PENDING:
        raise PermissionDenied("账号当前无需继续认证")
    ensure_pending_account_current(user)
    return VerificationSessionOut(
        verification_token=create_verification_token(user.id, settings.secret_key),
        user=UserOut.model_validate(user),
    )


async def refresh_user(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)
    if user is None or user.status != USER_ACTIVE:
        raise Unauthorized("刷新令牌无效或账号不可用")
    return await get_user(db, user.id)


async def update_profile(
    db: AsyncSession,
    user: User,
    *,
    nickname: str | None,
    contact: str | None,
    contact_provided: bool,
) -> User:
    if nickname is not None:
        cleaned_nickname = nickname.strip()
        if not cleaned_nickname:
            raise Conflict("昵称不能为空", status_code=422)
        user.nickname = cleaned_nickname
    if contact_provided:
        user.contact = _clean_optional(contact)
    await db.commit()
    return await get_user(db, user.id)


async def list_users(
    db: AsyncSession,
    *,
    status: str | None,
    query: str | None,
    limit: int,
    offset: int,
) -> Page[UserOut]:
    filters = []
    if status:
        filters.append(User.status == status)
    cleaned_query = query.strip() if query else None
    if cleaned_query:
        filters.append(
            User.student_id.contains(cleaned_query, autoescape=True)
            | User.nickname.contains(cleaned_query, autoescape=True)
            | User.campus_email.contains(cleaned_query.casefold(), autoescape=True)
        )
    total = int(await db.scalar(select(func.count(User.id)).where(*filters)) or 0)
    result = await db.execute(
        select(User)
        .where(*filters)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return Page(
        items=[UserOut.model_validate(user) for user in result.scalars().unique()],
        total=total,
        limit=limit,
        offset=offset,
    )


async def ban_user(db: AsyncSession, *, target_id: int, admin_id: int) -> User:
    if target_id == admin_id:
        raise Conflict("不能封禁自己")
    user = await db.get(User, target_id)
    if user is None:
        raise NotFound("用户不存在")
    user.status = USER_BANNED
    admin_audit_service.add_entry(
        db,
        actor_user_id=admin_id,
        action="user.banned",
        target_type="user",
        target_id=user.id,
    )
    await db.commit()
    return await get_user(db, user.id)


async def create_admin(
    db: AsyncSession,
    settings: Settings,
    *,
    student_id: str,
    nickname: str,
    campus_email: str,
    password: str,
    grade: int,
    college_id: int | None,
) -> User:
    """供 CLI 调用的管理员创建服务。"""
    normalized_id = student_id.strip()
    if not STUDENT_ID_PATTERN.fullmatch(normalized_id) or len(password) < 8:
        raise Conflict("管理员账号参数无效", status_code=422)
    normalized_email = validate_campus_email(settings, campus_email)
    user = User(
        student_id=normalized_id,
        nickname=nickname.strip() or generate_nickname(),
        student_type="本科",
        grade=grade,
        college_id=college_id,
        campus_email=normalized_email,
        password_hash=hash_password(password),
        verification_method="email",
        role="admin",
        status=USER_ACTIVE,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise Conflict("管理员账号已存在或不可用") from exc
    return await get_user(db, user.id)
