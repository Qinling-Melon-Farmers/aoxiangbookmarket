"""管理端治理与审计接口的数据契约。"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import UTCDateTime


class ListingModerationIn(BaseModel):
    status: Literal["在售", "已预留", "已售", "已下架"]
    reason: str | None = Field(default=None, max_length=1000)


class CourseRevisionIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)


class TextbookRevisionIn(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    isbn: str | None = Field(default=None, max_length=32)
    author: str | None = Field(default=None, max_length=255)
    publisher: str | None = Field(default=None, max_length=128)
    edition: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def require_a_valid_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("至少提供一个待修订字段")
        if "title" in self.model_fields_set and (self.title is None or not self.title.strip()):
            raise ValueError("教材标题不能为空")
        return self


class CourseAliasIn(BaseModel):
    alias: str = Field(min_length=1, max_length=128)


class TextbookAliasIn(BaseModel):
    alias: str = Field(min_length=1, max_length=255)


class AliasOut(BaseModel):
    id: int
    alias: str
    source: str


class AdminAuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int
    action: str
    target_type: str
    target_id: int
    reason: str | None
    created_at: UTCDateTime
