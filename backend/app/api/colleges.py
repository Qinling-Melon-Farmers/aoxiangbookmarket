"""院系列表（公开）。"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.college import College
from app.schemas.common import CollegeOut

router = APIRouter(prefix="/colleges", tags=["院系"])


@router.get("", response_model=list[CollegeOut])
async def list_colleges(db: AsyncSession = Depends(get_db)) -> list[CollegeOut]:
    result = await db.execute(select(College).order_by(College.code))
    return [CollegeOut.model_validate(c) for c in result.scalars()]
