"""认证路由：注册 / 邮箱验证 / 登录 / 令牌 / 个人信息。

验证码投递经 code_channels 注册表选择通道，本文件不感知具体通道。
"""

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, require_user
from app.core.config import Settings, get_settings
from app.core.errors import Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginIn,
    MeUpdateIn,
    RefreshIn,
    RegisterIn,
    RegisterOut,
    SendCodeIn,
    SendCodeOut,
    TokenOut,
    VerifyEmailIn,
    issue_tokens,
)
from app.schemas.common import UserOut
from app.services import auth_service
from app.services.code_channels import deliver_code
from app.services.kv import build_kv

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/register", response_model=RegisterOut)
async def register(
    data: RegisterIn,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
    ip: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> RegisterOut:
    user = await auth_service.register_user(db, settings, data)
    code = await auth_service.issue_code(
        db, build_kv(settings.redis_url), settings, email=user.email, ip=ip
    )
    dev_code = deliver_code(background_tasks, settings, user.email, code)
    return RegisterOut(
        user=UserOut.model_validate(user), dev_code=dev_code, sent_by_mail=dev_code is None
    )


@router.post("/send-code", response_model=SendCodeOut)
async def send_code(
    data: SendCodeIn,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
    ip: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SendCodeOut:
    code = await auth_service.issue_code(
        db, build_kv(settings.redis_url), settings, email=data.email, ip=ip
    )
    dev_code = deliver_code(background_tasks, settings, data.email, code)
    return SendCodeOut(sent=dev_code is None, dev_code=dev_code)


@router.post("/verify-email", response_model=TokenOut)
async def verify_email(
    data: VerifyEmailIn,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TokenOut:
    await auth_service.verify_code(db, settings, email=data.email, code=data.code)
    user = await auth_service.find_by_email(db, data.email)
    user = await auth_service.activate_user(db, user)
    return issue_tokens(user, settings)


@router.post("/login", response_model=TokenOut)
async def login(
    data: LoginIn,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TokenOut:
    user = await auth_service.login_user(db, settings, data.account, data.password)
    return issue_tokens(user, settings)


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    data: RefreshIn,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TokenOut:
    try:
        user_id = decode_token(data.refresh_token, settings.secret_key, "refresh")
    except Exception as exc:
        raise Unauthorized("刷新令牌无效或已过期") from exc
    user = await db.get(User, user_id)
    if user is None:
        raise Unauthorized("用户不存在")
    return issue_tokens(user, settings)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(require_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut)
async def update_me(
    data: MeUpdateIn,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    user.contact = data.contact
    await db.commit()
    return UserOut.model_validate(user)
