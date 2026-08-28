"""认证相关 Schema。"""

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import UserOut


class RegisterIn(BaseModel):
    student_id: str = Field(pattern=r"^\d{6,15}$", description="学号，本科学号 10 位")
    real_name: str = Field(min_length=1, max_length=64)
    # MVP 仅开放本科生
    student_type: Literal["本科"] = "本科"
    grade: int = Field(ge=2015, le=2030, description="入学年份")
    college_id: int
    email: EmailStr
    password: str = Field(min_length=8, max_length=64)
    contact: str | None = Field(default=None, max_length=255)


class SendCodeIn(BaseModel):
    email: EmailStr


class VerifyEmailIn(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


class LoginIn(BaseModel):
    account: str = Field(min_length=1, max_length=255, description="学号或邮箱")
    password: str = Field(min_length=1, max_length=64)


class RefreshIn(BaseModel):
    refresh_token: str


class MeUpdateIn(BaseModel):
    contact: str | None = Field(default=None, max_length=255)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class RegisterOut(BaseModel):
    user: UserOut
    # 仅开发环境回显，便于无 SMTP 时联调；生产恒为 None
    dev_code: str | None = None
    sent_by_mail: bool


class SendCodeOut(BaseModel):
    sent: bool
    dev_code: str | None = None


def issue_tokens(user, settings) -> TokenOut:
    from app.core.security import create_access_token, create_refresh_token

    return TokenOut(
        access_token=create_access_token(
            user.id, settings.secret_key, settings.access_token_expire_minutes
        ),
        refresh_token=create_refresh_token(
            user.id, settings.secret_key, settings.refresh_token_expire_days
        ),
        user=UserOut.model_validate(user),
    )
