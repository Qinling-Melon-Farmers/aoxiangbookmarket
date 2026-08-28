"""跨模块复用的基础 Schema：输出模型与统一分页信封。"""

from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

from app.models.user import User

T = TypeVar("T")


class CollegeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    campus: str | None = None


class SellerBriefOut(BaseModel):
    """卖家简况。contact 仅对登录用户返回（路由层控制）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    real_name: str
    grade: int
    contact: str | None = None
    college: CollegeOut | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: str
    real_name: str
    student_type: str
    grade: int
    email: str
    contact: str | None = None
    role: str
    status: str
    created_at: datetime
    college: CollegeOut | None = None


class Page(BaseModel, Generic[T]):
    """统一分页信封：所有列表类接口复用，字段含义全局一致。"""

    items: list[T]
    total: int
    limit: int
    offset: int


def hide_contact(seller: User, out: SellerBriefOut, *, show: bool) -> SellerBriefOut:
    """游客不可见联系方式（AGENTS.md §1.2）。"""
    if not show:
        out.contact = None
    return out
