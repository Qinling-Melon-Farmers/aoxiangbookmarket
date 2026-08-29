"""认证数据契约；业务规则和令牌签发均由 service 完成。"""

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import UserOut


class RegisterIn(BaseModel):
    student_id: str = Field(pattern=r"^\d{6,15}$")
    nickname: str | None = Field(default=None, max_length=64)
    student_type: Literal["本科"] = "本科"
    grade: int = Field(ge=2015, le=2030, description="入学年份")
    college_id: int
    campus_email: EmailStr | None = None
    password: str = Field(min_length=8, max_length=64)
    contact: str | None = Field(default=None, max_length=255)
    verification_method: Literal["email", "campus_card"]


class SendCodeIn(BaseModel):
    campus_email: EmailStr


class VerifyEmailIn(BaseModel):
    campus_email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


class LoginIn(BaseModel):
    account: str = Field(min_length=1, max_length=255, description="学号或邮箱")
    password: str = Field(min_length=1, max_length=64)


class RefreshIn(BaseModel):
    refresh_token: str


class MeUpdateIn(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    contact: str | None = Field(default=None, max_length=255)


class TokenOut(BaseModel):
    session_scope: Literal["business"] = "business"
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class VerificationSessionOut(BaseModel):
    session_scope: Literal["verification"] = "verification"
    verification_token: str
    token_type: str = "bearer"
    user: UserOut


class RegisterOut(VerificationSessionOut):
    dev_code: str | None = None
    sent_by_mail: bool = False


class SendCodeOut(BaseModel):
    sent: bool
    dev_code: str | None = None


LoginOut = TokenOut | VerificationSessionOut
