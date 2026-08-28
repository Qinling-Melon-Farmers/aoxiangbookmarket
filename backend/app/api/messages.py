"""站内留言：发送 / 会话列表 / 会话详情。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep, require_active_user, require_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import Page, SellerBriefOut
from app.schemas.message import ConversationOut, MessageOut, MessageSendIn, ThreadOut
from app.services import message_service

router = APIRouter(prefix="/messages", tags=["留言"])


@router.post("", response_model=MessageOut)
async def send_message(
    data: MessageSendIn,
    user: User = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> MessageOut:
    message = await message_service.send_message(
        db, user, listing_id=data.listing_id, content=data.content, to_user_id=data.to_user_id
    )
    return MessageOut.model_validate(message)


@router.get("/conversations", response_model=Page[ConversationOut])
async def my_conversations(
    page: PageParamsDep,
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> Page[ConversationOut]:
    rows = await message_service.list_conversations(db, user.id)
    items = [
        ConversationOut(
            listing_id=row["listing_id"],
            listing_title=row["listing_title"],
            peer=SellerBriefOut.model_validate(row["peer"]),
            last_message=row["last_message"],
            last_time=row["last_time"],
            unread=row["unread"],
        )
        for row in rows[page.offset : page.offset + page.limit]
    ]
    return Page(items=items, total=len(rows), limit=page.limit, offset=page.offset)


@router.get("/thread", response_model=ThreadOut)
async def get_thread(
    listing_id: int = Query(...),
    peer_id: int = Query(...),
    user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> ThreadOut:
    messages = await message_service.get_thread(
        db, user.id, listing_id=listing_id, peer_id=peer_id
    )
    peer = await db.get(User, peer_id)
    return ThreadOut(
        listing_id=listing_id,
        peer=SellerBriefOut.model_validate(peer),
        messages=[MessageOut.model_validate(m) for m in messages],
    )
