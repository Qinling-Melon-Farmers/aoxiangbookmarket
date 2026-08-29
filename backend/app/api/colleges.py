"""院系列表（公开）。"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep
from app.db.session import get_db
from app.schemas.common import CollegeOut, Page
from app.services import college_service

router = APIRouter(prefix="/colleges", tags=["院系"])


@router.get("", response_model=Page[CollegeOut])
async def list_colleges(
    page: PageParamsDep,
    db: AsyncSession = Depends(get_db),
) -> Page[CollegeOut]:
    items, total = await college_service.list_colleges(db, limit=page.limit, offset=page.offset)
    return Page(
        items=[CollegeOut.model_validate(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
