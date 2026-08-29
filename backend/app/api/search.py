"""教材直搜（公开）：教材名 / ISBN / 别名模糊搜索，附在售数量。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PageParamsDep, ip_rate_limit
from app.db.session import get_db
from app.schemas.common import Page
from app.schemas.course import TextbookSearchItem
from app.services import search_service

router = APIRouter(prefix="/search", tags=["搜索"])
search_rate_limit = ip_rate_limit("search", "search_rate_limit")


@router.get(
    "/textbooks",
    response_model=Page[TextbookSearchItem],
    dependencies=[Depends(search_rate_limit)],
)
async def search_textbooks(
    page: PageParamsDep,
    q: str = Query(min_length=1, max_length=128, description="教材名/ISBN/别名"),
    db: AsyncSession = Depends(get_db),
) -> Page[TextbookSearchItem]:
    rows, total = await search_service.search_textbooks(db, q, limit=page.limit, offset=page.offset)
    items = []
    for textbook, count in rows:
        item = TextbookSearchItem.model_validate(textbook)
        item.on_sale_count = count
        items.append(item)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)
