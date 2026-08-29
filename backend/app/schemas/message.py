"""站内留言数据契约。"""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import SellerBriefOut, UTCDateTime


class MessageSendIn(BaseModel):
    listing_id: int
    content: str = Field(min_length=1, max_length=500)
    to_user_id: int | None = None

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("留言内容不能为空")
        return cleaned


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_id: int
    from_user_id: int
    to_user_id: int
    content: str
    is_read: bool
    created_at: UTCDateTime


class ConversationOut(BaseModel):
    listing_id: int
    listing_title: str | None = None
    peer: SellerBriefOut
    last_message: str
    last_time: UTCDateTime
    unread: int


class UnreadCountOut(BaseModel):
    unread: int
