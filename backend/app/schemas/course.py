"""课程与教材搜索 Schema。"""

from pydantic import BaseModel, ConfigDict

from app.schemas.common import CollegeOut
from app.schemas.listing import TextbookOut


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_code: str
    name: str
    term: str | None = None
    college: CollegeOut | None = None
    textbooks: list[TextbookOut] = []


class TextbookSearchItem(TextbookOut):
    on_sale_count: int = 0
