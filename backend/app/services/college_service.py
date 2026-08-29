"""学院基础数据查询。"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.college import College


async def list_colleges(db: AsyncSession, *, limit: int, offset: int) -> tuple[list[College], int]:
    total = (await db.execute(select(func.count()).select_from(College))).scalar_one()
    rows = await db.execute(
        select(College).order_by(College.code, College.id).limit(limit).offset(offset)
    )
    return list(rows.scalars().all()), int(total)
