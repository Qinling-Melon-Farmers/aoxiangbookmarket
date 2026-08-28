"""站内留言业务逻辑：基于商品的双方会话，未读数，已读回执。"""

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, PermissionDenied
from app.models.listing import Listing
from app.models.message import Message
from app.models.user import User


async def send_message(
    db: AsyncSession, sender: User, *, listing_id: int, content: str, to_user_id: int | None
) -> Message:
    listing = (
        await db.execute(select(Listing).where(Listing.id == listing_id))
    ).scalar_one_or_none()
    if listing is None:
        raise NotFound("出售信息不存在")

    if sender.id == listing.seller_id:
        # 卖家回复：必须指定买家；只允许回复给自己留言过的人
        if to_user_id is None:
            raise PermissionDenied("回复留言需指定对方用户", status_code=422)
        exists_stmt = select(Message.id).where(
            Message.listing_id == listing_id,
            Message.from_user_id == to_user_id,
            Message.to_user_id == sender.id,
        )
        if (await db.execute(exists_stmt.limit(1))).scalar_one_or_none() is None:
            raise PermissionDenied("对方未在你的商品下留言")
    else:
        if to_user_id is not None and to_user_id != listing.seller_id:
            raise PermissionDenied("收件人只能是卖家")
        to_user_id = listing.seller_id

    if to_user_id == sender.id:
        raise Conflict("不能给自己留言")

    message = Message(
        listing_id=listing_id, from_user_id=sender.id, to_user_id=to_user_id, content=content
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


async def list_conversations(db: AsyncSession, user_id: int) -> list[dict]:
    """我的全部会话：(商品, 对方) 分组，含最后一条、未读数。"""
    pmin, pmax = _peer_min(), _peer_max()
    grouped = (
        select(
            Message.listing_id,
            pmin.label("peer_a"),
            pmax.label("peer_b"),
            func.max(Message.id).label("last_id"),
            func.sum(
                case((and_(Message.to_user_id == user_id, Message.is_read.is_(False)), 1), else_=0)
            ).label("unread"),
        )
        .where(or_(Message.from_user_id == user_id, Message.to_user_id == user_id))
        .group_by(Message.listing_id, pmin, pmax)
        .subquery()
    )
    rows = (
        await db.execute(
            select(
                grouped.c.listing_id, grouped.c.peer_a, grouped.c.peer_b, grouped.c.unread, Message
            )
            .join(Message, Message.id == grouped.c.last_id)
            .order_by(Message.created_at.desc())
        )
    ).all()

    conversations = []
    for listing_id, peer_a, peer_b, unread, last in rows:
        peer_id = peer_b if user_id == peer_a else peer_a
        peer = await db.get(User, peer_id)
        listing = await db.get(Listing, listing_id)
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
    return conversations


async def get_thread(
    db: AsyncSession, user_id: int, *, listing_id: int, peer_id: int
) -> list[Message]:
    """双方会话详情，并把对方发给我的标记为已读。非参与者返回空列表由路由判 403。"""
    involved = or_(
        and_(Message.from_user_id == user_id, Message.to_user_id == peer_id),
        and_(Message.from_user_id == peer_id, Message.to_user_id == user_id),
    )
    exists_stmt = select(Message.id).where(Message.listing_id == listing_id, involved).limit(1)
    if (await db.execute(exists_stmt)).scalar_one_or_none() is None:
        raise PermissionDenied("无权查看该会话")

    messages = list(
        (
            await db.execute(
                select(Message)
                .where(Message.listing_id == listing_id, involved)
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        )
        .scalars()
        .unique()
        .all()
    )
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
    return messages
