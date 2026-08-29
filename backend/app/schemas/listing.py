"""出售信息数据契约。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import CollegeOut, SellerBriefOut, UTCDateTime

TextbookCondition = Literal["全新", "九成新", "八成新及以下"]
DeliveryMode = Literal["买家自取", "卖家送达"]
SellerListingStatusIn = Literal["在售", "已预留", "已售"]


class TextbookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    isbn: str | None = None
    author: str | None = None
    publisher: str | None = None
    edition: str | None = None


class TextbookInlineIn(BaseModel):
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
    handoff_location: str
    description: str | None = None
    status: str
    views: int
    created_at: UTCDateTime
    textbook: TextbookOut
    course: CourseBriefOut | None = None
    college: CollegeOut | None = None
    seller: SellerBriefOut
    images: list[ListingImageOut] = Field(default_factory=list)
    contact_visible: bool = False
    catalog_relation: bool = False


class ListingCreateIn(BaseModel):
    price_fen: int = Field(gt=0, le=10_000_000, description="价格，单位：分")
    condition: TextbookCondition
    delivery: DeliveryMode = "买家自取"
    handoff_location: str = Field(min_length=2, max_length=255, description="交接地点或送达范围")
    description: str | None = Field(default=None, max_length=2000)
    course_id: int | None = None
    textbook_id: int | None = None
    textbook: TextbookInlineIn | None = None

    @model_validator(mode="after")
    def check_textbook(self) -> "ListingCreateIn":
        if (self.textbook_id is None) == (self.textbook is None):
            raise ValueError("textbook_id 与 textbook 必须二选一")
        return self


class ListingUpdateIn(BaseModel):
    price_fen: int | None = Field(default=None, gt=0, le=10_000_000)
    condition: TextbookCondition | None = None
    delivery: DeliveryMode | None = None
    handoff_location: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    # “已下架”只由管理端治理接口设置，卖家不能借普通编辑接口撤销管理处置。
    status: SellerListingStatusIn | None = None
