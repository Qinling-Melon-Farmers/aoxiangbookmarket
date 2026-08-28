"""课程检索（公开）：课程号 / 课程名模糊搜索。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep
from app.db.session import get_db
from app.schemas.common import Page
from app.schemas.course import CourseOut
from app.services import search_service

router = APIRouter(prefix="/courses", tags=["课程"])


@router.get("", response_model=Page[CourseOut])
async def search_courses(
    page: PageParamsDep,
    q: str = Query(min_length=1, max_length=64, description="课程号或课程名，支持模糊"),
    db: AsyncSession = Depends(get_db),
) -> Page[CourseOut]:
    items, total = await search_service.search_courses(
        db, q, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[CourseOut.model_validate(c) for c in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
