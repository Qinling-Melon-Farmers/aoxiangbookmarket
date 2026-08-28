"""站内留言 Schema。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import SellerBriefOut


class MessageSendIn(BaseModel):
    listing_id: int
    content: str = Field(min_length=1, max_length=500)
    # 卖家回复时指定买家；买家发起时忽略该字段（收件人恒为卖家）
    to_user_id: int | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_id: int
    from_user_id: int
    to_user_id: int
    content: str
    is_read: bool
    created_at: datetime


class ThreadOut(BaseModel):
    listing_id: int
    peer: SellerBriefOut
    messages: list[MessageOut]


class ConversationOut(BaseModel):
    listing_id: int
    listing_title: str | None = None
    peer: SellerBriefOut
    last_message: str
    last_time: datetime
    unread: int
