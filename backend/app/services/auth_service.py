"""注册验证码与账号业务逻辑。"""

import random
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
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
from app.core.security import hash_code, hash_password, verify_password
from app.models.auth_code import AuthCode
from app.models.college import College
from app.models.enums import USER_ACTIVE, USER_PENDING
from app.models.user import User
from app.services.kv import KV


def generate_code() -> str:
    return f"{random.randint(0, 999999):06d}"


def validate_campus_email(settings: Settings, email: str) -> None:
    lowered = email.strip().lower()
    if not any(lowered.endswith(suffix) for suffix in settings.campus_suffixes):
        allowed = "、".join(settings.campus_suffixes)
        raise DomainNotAllowed(f"仅支持校园邮箱注册（{allowed}）")


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def issue_code(
    db: AsyncSession,
    kv: KV,
    settings: Settings,
    *,
    email: str,
    ip: str | None,
    purpose: str = "register",
) -> str:
    """生成并落库验证码，返回明文码（是否发送/回显由路由层决定）。"""
    email = email.strip().lower()
    validate_campus_email(settings, email)

    if await kv.get(f"code:intvl:{email}"):
        raise PermissionDenied(
            "发送太频繁，请稍后再试", code="rate_limited", status_code=429
        )
    daily = await kv.incr(f"code:daily:{email}", 86400)
    if daily > settings.code_daily_limit:
        raise PermissionDenied(
            "今日发送次数已达上限", code="rate_limited", status_code=429
        )

    code = generate_code()
    record = AuthCode(
        email=email,
        code_hash=hash_code(code, settings.secret_key),
        purpose=purpose,
        expires_at=_utcnow() + timedelta(seconds=settings.code_expire_seconds),
        ip=ip,
    )
    db.add(record)
    await db.commit()
    await kv.set(f"code:intvl:{email}", "1", settings.code_resend_interval_seconds)
    return code


async def verify_code(
    db: AsyncSession, settings: Settings, *, email: str, code: str, purpose: str = "register"
) -> None:
    email = email.strip().lower()
    now = _utcnow()
    result = await db.execute(
        select(AuthCode)
        .where(
            AuthCode.email == email,
            AuthCode.purpose == purpose,
            AuthCode.used.is_(False),
        )
        .order_by(AuthCode.created_at.desc())
        .limit(3)
    )
    for record in result.scalars():
        if record.error_count >= settings.code_max_verify_errors:
            continue
        if record.expires_at < now:
            continue
        if record.code_hash != hash_code(code, settings.secret_key):
            record.error_count += 1
            if record.error_count >= settings.code_max_verify_errors:
                record.used = True
            await db.commit()
            continue
        record.used = True
        await db.commit()
        return
    raise InvalidCode("验证码错误或已过期")


async def register_user(db: AsyncSession, settings: Settings, data: Any) -> User:
    validate_campus_email(settings, data.email)
    for field, value in (("学号", data.student_id), ("邮箱", data.email)):
        existing = await db.execute(
            select(User).where(getattr(User, "student_id" if field == "学号" else "email") == value)
        )
        if existing.scalar_one_or_none() is not None:
            raise Conflict(f"该{field}已被注册")

    college = await db.get(College, data.college_id)
    if college is None:
        raise NotFound("学院不存在")

    user = User(
        student_id=data.student_id,
        real_name=data.real_name,
        student_type=data.student_type,
        grade=data.grade,
        college_id=data.college_id,
        email=data.email.strip().lower(),
        password_hash=hash_password(data.password),
        contact=data.contact,
        status=USER_PENDING,
    )
    db.add(user)
    await db.commit()
    # 重新查询以加载 college 关联（selectin），供序列化使用
    return (await db.execute(select(User).where(User.id == user.id))).scalar_one()


async def login_user(db: AsyncSession, settings: Settings, account: str, password: str) -> User:
    result = await db.execute(
        select(User).where(
            (User.student_id == account.strip()) | (User.email == account.strip().lower())
        )
    )
    user = result.scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise Unauthorized("学号/邮箱或密码错误")
    if user.status == "封禁":
        raise PermissionDenied("账号已被封禁，请联系管理员")
    if user.status == USER_PENDING:
        raise PermissionDenied("请先完成校园邮箱验证", code="pending_verification")
    return user


async def find_by_email(db: AsyncSession, email: str) -> User:
    user = await db.execute(select(User).where(User.email == email.strip().lower()))
    found = user.scalar_one_or_none()
    if found is None:
        raise NotFound("用户不存在")
    return found


async def activate_user(db: AsyncSession, user: User) -> User:
    """人工审核兜底 / 邮箱验证通过后统一置为正常。"""
    user.status = USER_ACTIVE
    await db.commit()
    return user
