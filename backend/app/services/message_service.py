"""站内留言业务逻辑：商品会话、分页、未读数和联系方式解锁。"""

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, PermissionDenied
from app.models.enums import ON_SALE, USER_ACTIVE
from app.models.listing import Listing
from app.models.message import Message
from app.models.user import User


async def _conversation_exists(
    db: AsyncSession, *, listing_id: int, user_a: int, user_b: int
) -> bool:
    involved = or_(
        and_(Message.from_user_id == user_a, Message.to_user_id == user_b),
        and_(Message.from_user_id == user_b, Message.to_user_id == user_a),
    )
    row = await db.execute(
        select(Message.id).where(Message.listing_id == listing_id, involved).limit(1)
    )
    return row.scalar_one_or_none() is not None


async def send_message(
    db: AsyncSession,
    sender: User,
    *,
    listing_id: int,
    content: str,
    to_user_id: int | None,
) -> Message:
    listing = await db.get(Listing, listing_id)
    if listing is None:
        raise NotFound("出售信息不存在")
    if listing.status == "已下架":
        raise PermissionDenied("该出售信息已下架，不能继续留言")

    if sender.id == listing.seller_id:
        if to_user_id is None:
            raise PermissionDenied("回复留言需指定对方用户", status_code=422)
        if not await _conversation_exists(
            db, listing_id=listing_id, user_a=sender.id, user_b=to_user_id
        ):
            raise PermissionDenied("对方未在你的商品下留言")
    else:
        if to_user_id is not None and to_user_id != listing.seller_id:
            raise PermissionDenied("收件人只能是卖家")
        to_user_id = listing.seller_id
        if listing.status != ON_SALE and not await _conversation_exists(
            db, listing_id=listing_id, user_a=sender.id, user_b=to_user_id
        ):
            raise PermissionDenied("非在售商品不能新建会话")

    if to_user_id == sender.id:
        raise Conflict("不能给自己留言")
    recipient = await db.get(User, to_user_id)
    if recipient is None or recipient.status != USER_ACTIVE:
        raise PermissionDenied("对方账号当前不可接收留言")

    message = Message(
        listing_id=listing_id,
        from_user_id=sender.id,
        to_user_id=to_user_id,
        content=content.strip(),
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)
    return message


def _peer_min():
    return case(
        (Message.from_user_id < Message.to_user_id, Message.from_user_id),
        else_=Message.to_user_id,
    )


def _peer_max():
    return case(
        (Message.from_user_id < Message.to_user_id, Message.to_user_id),
        else_=Message.from_user_id,
    )


async def list_conversations(
    db: AsyncSession,
    user_id: int,
    *,
    limit: int,
    offset: int,
) -> tuple[list[dict], int]:
    pmin, pmax = _peer_min(), _peer_max()
    grouped = (
        select(
            Message.listing_id,
            pmin.label("peer_a"),
            pmax.label("peer_b"),
            func.max(Message.id).label("last_id"),
            func.sum(
                case(
                    (and_(Message.to_user_id == user_id, Message.is_read.is_(False)), 1),
                    else_=0,
                )
            ).label("unread"),
        )
        .where(or_(Message.from_user_id == user_id, Message.to_user_id == user_id))
        .group_by(Message.listing_id, pmin, pmax)
        .subquery()
    )
    total = (await db.execute(select(func.count()).select_from(grouped))).scalar_one()
    rows = (
        await db.execute(
            select(
                grouped.c.listing_id,
                grouped.c.peer_a,
                grouped.c.peer_b,
                grouped.c.unread,
                Message,
            )
            .join(Message, Message.id == grouped.c.last_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()

    conversations: list[dict] = []
    for listing_id, peer_a, peer_b, unread, last in rows:
        peer_id = peer_b if user_id == peer_a else peer_a
        peer = await db.get(User, peer_id)
        listing = await db.get(Listing, listing_id)
        if peer is None:
            continue
        conversations.append(
            {
                "listing_id": listing_id,
                "listing_title": listing.textbook.title if listing else None,
                "peer": peer,
                "last_message": last.content,
                "last_time": last.created_at,
                "unread": int(unread or 0),
            }
        )
    return conversations, total


async def unread_count(db: AsyncSession, user_id: int) -> int:
    value = await db.execute(
        select(func.count())
        .select_from(Message)
        .where(
            Message.to_user_id == user_id,
            Message.is_read.is_(False),
        )
    )
    return int(value.scalar_one())


async def get_thread(
    db: AsyncSession,
    user_id: int,
    *,
    listing_id: int,
    peer_id: int,
    limit: int,
    offset: int,
) -> tuple[list[Message], int]:
    involved = or_(
        and_(Message.from_user_id == user_id, Message.to_user_id == peer_id),
        and_(Message.from_user_id == peer_id, Message.to_user_id == user_id),
    )
    conditions = (Message.listing_id == listing_id, involved)
    total = (
        await db.execute(select(func.count()).select_from(Message).where(*conditions))
    ).scalar_one()
    if total == 0:
        raise PermissionDenied("无权查看该会话")
    if await db.get(User, peer_id) is None:
        raise NotFound("会话用户不存在")

    # offset=0 固定返回最新一页，避免长会话只显示最早的消息；每页内部仍按
    # 时间正序展示。后续 offset 增大时依次读取更早的页面。
    messages = list(
        (
            await db.execute(
                select(Message)
                .where(*conditions)
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    messages.reverse()
    await db.execute(
        update(Message)
        .where(
            Message.listing_id == listing_id,
            Message.from_user_id == peer_id,
            Message.to_user_id == user_id,
            Message.is_read.is_(False),
        )
        .values(is_read=True)
    )
    await db.commit()
    return messages, int(total)
