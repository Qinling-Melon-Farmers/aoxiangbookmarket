"""出售信息相关 Schema。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.course import Course, Textbook
from app.schemas.common import CollegeOut, SellerBriefOut

TextbookCondition = Literal["全新", "九成新", "八成新及以下"]
DeliveryMode = Literal["自取", "快递"]
ListingStatusIn = Literal["在售", "已预留", "已售", "已下架"]


class TextbookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    isbn: str | None = None
    author: str | None = None
    publisher: str | None = None
    edition: str | None = None


class TextbookInlineIn(BaseModel):
    """发布时教材不存在库中的内联创建。"""

    title: str = Field(min_length=1, max_length=255)
    isbn: str | None = Field(default=None, max_length=32)
    author: str | None = Field(default=None, max_length=255)
    publisher: str | None = Field(default=None, max_length=128)
    edition: str | None = Field(default=None, max_length=64)


class CourseBriefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_code: str
    name: str
    term: str | None = None


class ListingImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    path: str
    sort: int


class ListingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    price_fen: int
    condition: str
    delivery: str
    pickup_location: str
    description: str | None = None
    status: str
    views: int
    created_at: datetime
    textbook: TextbookOut
    course: CourseBriefOut | None = None
    college: CollegeOut | None = None
    seller: SellerBriefOut
    images: list[ListingImageOut] = []


class ListingCreateIn(BaseModel):
    price_fen: int = Field(gt=0, le=10_000_000, description="价格，单位：分")
    condition: TextbookCondition
    delivery: DeliveryMode = "自取"
    pickup_location: str = Field(min_length=2, max_length=255, description="自取地点")
    description: str | None = Field(default=None, max_length=2000)
    course_id: int | None = None
    college_id: int | None = Field(
        default=None, description="缺省取卖家所在学院"
    )
    textbook_id: int | None = None
    textbook: TextbookInlineIn | None = None

    @model_validator(mode="after")
    def _check_textbook(self) -> "ListingCreateIn":
        if (self.textbook_id is None) == (self.textbook is None):
            raise ValueError("textbook_id 与 textbook 二选一")
        return self


class ListingUpdateIn(BaseModel):
    price_fen: int | None = Field(default=None, gt=0, le=10_000_000)
    condition: TextbookCondition | None = None
    delivery: DeliveryMode | None = None
    pickup_location: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    status: ListingStatusIn | None = None


def course_brief(course: Course | None) -> CourseBriefOut | None:
    if course is None:
        return None
    return CourseBriefOut.model_validate(course)


def textbook_out(tb: Textbook) -> TextbookOut:
    return TextbookOut.model_validate(tb)
