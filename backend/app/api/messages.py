"""站内留言：发送、分页会话、分页线程与未读总数。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep, message_rate_limit, require_active_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import Page, SellerBriefOut
from app.schemas.message import (
    ConversationOut,
    MessageOut,
    MessageSendIn,
    UnreadCountOut,
)
from app.services import message_service

router = APIRouter(prefix="/messages", tags=["留言"])


@router.post("", response_model=MessageOut, dependencies=[Depends(message_rate_limit)])
async def send_message(
    data: MessageSendIn,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> MessageOut:
    message = await message_service.send_message(
        db,
        user,
        listing_id=data.listing_id,
        content=data.content,
        to_user_id=data.to_user_id,
    )
    return MessageOut.model_validate(message)


@router.get("/conversations", response_model=Page[ConversationOut])
async def my_conversations(
    page: PageParamsDep,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Page[ConversationOut]:
    rows, total = await message_service.list_conversations(
        db, user.id, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[
            ConversationOut(
                listing_id=row["listing_id"],
                listing_title=row["listing_title"],
                peer=SellerBriefOut.model_validate(row["peer"]),
                last_message=row["last_message"],
                last_time=row["last_time"],
                unread=row["unread"],
            )
            for row in rows
        ],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/unread-count", response_model=UnreadCountOut)
async def get_unread_count(
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadCountOut:
    return UnreadCountOut(unread=await message_service.unread_count(db, user.id))


@router.get("/thread", response_model=Page[MessageOut])
async def get_thread(
    page: PageParamsDep,
    listing_id: int = Query(..., ge=1),
    peer_id: int = Query(..., ge=1),
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Page[MessageOut]:
    messages, total = await message_service.get_thread(
        db,
        user.id,
        listing_id=listing_id,
        peer_id=peer_id,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[MessageOut.model_validate(message) for message in messages],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
