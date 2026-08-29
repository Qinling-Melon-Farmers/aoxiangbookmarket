"""跨模块复用的基础 Schema：输出模型与统一分页信封。"""

from datetime import UTC, datetime
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict

T = TypeVar("T")


def _as_utc(value: datetime) -> datetime:
    """把数据库返回的 naive UTC 或任意 aware 时间统一为 UTC。"""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


UTCDateTime = Annotated[datetime, AfterValidator(_as_utc)]


class CollegeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    campus: str | None = None


class SellerBriefOut(BaseModel):
    """卖家简况；contact 仅按商品会话参与关系由路由显式放行。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nickname: str
    grade: int
    contact: str | None = None
    college: CollegeOut | None = None


class UserOut(BaseModel):
    """本人或管理员可见的私有账号响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: str
    nickname: str
    student_type: Literal["本科", "硕士", "博士"]
    grade: int
    campus_email: str | None
    verification_method: Literal["email", "campus_card"]
    contact: str | None = None
    role: Literal["student", "admin"]
    status: Literal["待验证", "正常", "封禁"]
    created_at: UTCDateTime
    college: CollegeOut | None = None


class Page(BaseModel, Generic[T]):
    """统一分页信封：所有列表类接口复用，字段含义全局一致。"""

    items: list[T]
    total: int
    limit: int
    offset: int
