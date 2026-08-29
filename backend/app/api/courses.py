"""课程检索（公开）：课程号 / 课程名模糊搜索。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep, ip_rate_limit
from app.db.session import get_db
from app.schemas.common import Page
from app.schemas.course import CourseOfferingOut, CourseOut
from app.services import search_service

router = APIRouter(prefix="/courses", tags=["课程"])
search_rate_limit = ip_rate_limit("search", "search_rate_limit")


@router.get("", response_model=Page[CourseOut], dependencies=[Depends(search_rate_limit)])
async def search_courses(
    page: PageParamsDep,
    q: str = Query(min_length=1, max_length=64, description="课程号或课程名，支持模糊"),
    term_key: str | None = Query(default=None, pattern=r"^\d{4}-\d{4}-[123]$"),
    db: AsyncSession = Depends(get_db),
) -> Page[CourseOut]:
    rows, total = await search_service.search_courses(
        db, q, term_key=term_key, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[
            CourseOut(
                id=row.course.id,
                course_code=row.course.course_code,
                name=row.course.name,
                latest_term=row.latest_term,
                available_terms=row.available_terms,
                textbooks=row.textbooks,
            )
            for row in rows
        ],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/{course_id}/offerings",
    response_model=Page[CourseOfferingOut],
    dependencies=[Depends(search_rate_limit)],
)
async def list_course_offerings(
    course_id: int,
    page: PageParamsDep,
    term_key: str | None = Query(default=None, pattern=r"^\d{4}-\d{4}-[123]$"),
    db: AsyncSession = Depends(get_db),
) -> Page[CourseOfferingOut]:
    rows, total = await search_service.list_course_offerings(
        db,
        course_id,
        term_key=term_key,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[CourseOfferingOut.model_validate(row) for row in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
