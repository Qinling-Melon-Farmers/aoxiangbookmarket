"""认证路由：注册 / 邮箱验证 / 登录 / 令牌 / 个人信息。

验证码投递经 code_channels 注册表选择通道，本文件不感知具体通道。
"""

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    client_ip,
    ip_rate_limit,
    require_profile_user,
    require_verification_user,
)
from app.core.config import Settings, get_settings
from app.core.errors import Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginIn,
    LoginOut,
    MeUpdateIn,
    RefreshIn,
    RegisterIn,
    RegisterOut,
    SendCodeIn,
    SendCodeOut,
    TokenOut,
    VerifyEmailIn,
)
from app.schemas.common import UserOut
from app.services import auth_service
from app.services.code_channels import deliver_code
from app.services.kv import build_kv

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post(
    "/register",
    response_model=RegisterOut,
    dependencies=[Depends(ip_rate_limit("register", "register_rate_limit"))],
)
async def register(
    data: RegisterIn,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
    ip: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> RegisterOut:
    user = await auth_service.register_user(db, settings, data)
    session = auth_service.issue_verification_session(user, settings)
    dev_code = None
    sent_by_mail = False
    if user.verification_method == "email" and user.campus_email is not None:
        code = await auth_service.issue_code(
            db,
            build_kv(settings.redis_url),
            settings,
            campus_email=user.campus_email,
            ip=ip,
        )
        dev_code = deliver_code(background_tasks, settings, user.campus_email, code)
        sent_by_mail = dev_code is None
    return RegisterOut(**session.model_dump(), dev_code=dev_code, sent_by_mail=sent_by_mail)


@router.post(
    "/send-code",
    response_model=SendCodeOut,
    dependencies=[Depends(ip_rate_limit("send-code", "send_code_ip_rate_limit"))],
)
async def send_code(
    data: SendCodeIn,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
    ip: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verification_user),
) -> SendCodeOut:
    campus_email = auth_service.require_owned_email_verification(
        user, settings, str(data.campus_email)
    )
    code = await auth_service.issue_code(
        db,
        build_kv(settings.redis_url),
        settings,
        campus_email=campus_email,
        ip=ip,
    )
    dev_code = deliver_code(background_tasks, settings, campus_email, code)
    return SendCodeOut(sent=dev_code is None, dev_code=dev_code)


@router.post("/verify-email", response_model=TokenOut)
async def verify_email(
    data: VerifyEmailIn,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
    session_user: User = Depends(require_verification_user),
) -> TokenOut:
    user = await auth_service.verify_email_and_activate(
        db,
        settings,
        session_user=session_user,
        campus_email=str(data.campus_email),
        code=data.code,
    )
    return auth_service.issue_business_tokens(user, settings)


@router.post(
    "/login",
    response_model=LoginOut,
    dependencies=[Depends(ip_rate_limit("login", "login_rate_limit"))],
)
async def login(
    data: LoginIn,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> LoginOut:
    user = await auth_service.login_user(db, data.account, data.password)
    if user.status == "待验证":
        return auth_service.issue_verification_session(user, settings)
    return auth_service.issue_business_tokens(user, settings)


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
    user = await auth_service.refresh_user(db, user_id)
    return auth_service.issue_business_tokens(user, settings)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(require_profile_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut)
async def update_me(
    data: MeUpdateIn,
    user: User = Depends(require_profile_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    user = await auth_service.update_profile(
        db,
        user,
        nickname=data.nickname,
        contact=data.contact,
        contact_provided="contact" in data.model_fields_set,
    )
    return UserOut.model_validate(user)
