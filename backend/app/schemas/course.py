"""课程与教材搜索 Schema。"""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.listing import TextbookOut


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_code: str
    name: str
    latest_term: str | None = None
    available_terms: list[str] = Field(default_factory=list)
    textbooks: list[TextbookOut] = Field(default_factory=list)


class TextbookSearchItem(TextbookOut):
    on_sale_count: int = 0


class TeachingUnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_code: str
    name: str


class CourseOfferingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lesson_code: str
    term: str
    credit: float | None = None
    teaching_unit: TeachingUnitOut | None = None
    textbooks: list[TextbookOut] = Field(default_factory=list)
