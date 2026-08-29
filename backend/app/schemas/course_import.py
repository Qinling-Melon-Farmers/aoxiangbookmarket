"""教务课程目录 JSON 交换契约与导入报告。"""

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.text_normalization import (
    normalize_course_code,
    normalize_display_text,
    normalize_isbn,
    normalize_optional_text,
    normalize_search_text,
)

CATALOG_SCHEMA_VERSION = "aoxiang-catalog-v1"
CAPTURE_SCHEMA_VERSION = "nwpu-capture-v1"
TEACHING_UNIT_MAP_SCHEMA_VERSION = "aoxiang-teaching-unit-map-v1"


def _require_timezone(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("exported_at 必须包含时区偏移")
    return value


def _normalize_raw_term(value: str) -> str | None:
    """按采集器同一规则把教务下拉框文本转换为规范学期键。"""
    text = normalize_display_text(value)
    direct = re.search(r"(\d{4})\s*[-—至]\s*(\d{4})\s*[-第]?\s*([123])(?:学期)?", text)
    if direct:
        return f"{direct.group(1)}-{direct.group(2)}-{direct.group(3)}"
    chinese = re.search(r"(\d{4})\s*[-—至]\s*(\d{4}).*第?\s*([一二三])\s*学期", text)
    if chinese:
        semester = {"一": "1", "二": "2", "三": "3"}[chinese.group(3)]
        return f"{chinese.group(1)}-{chinese.group(2)}-{semester}"
    seasonal = re.search(r"(\d{4})\s*[-—至]\s*(\d{4}).*(秋|春|夏|短)(?:季|学期)?", text)
    if seasonal:
        semester = {"秋": "1", "春": "2", "夏": "3", "短": "3"}[seasonal.group(3)]
        return f"{seasonal.group(1)}-{seasonal.group(2)}-{semester}"
    return None


class CatalogTextbookIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    isbn: str | None = Field(default=None, max_length=32)
    author: str | None = Field(default=None, max_length=255)
    publisher: str | None = Field(default=None, max_length=128)
    edition: str | None = Field(default=None, max_length=64)

    @field_validator("title", mode="before")
    @classmethod
    def clean_title(cls, value: str) -> str:
        return normalize_display_text(value)

    @field_validator("author", "publisher", "edition", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = normalize_display_text(value)
        return cleaned or None

    @field_validator("isbn")
    @classmethod
    def validate_isbn(cls, value: str | None) -> str | None:
        return normalize_isbn(value)


class CatalogRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    external_id: str = Field(min_length=1, max_length=128)
    lesson_code: str = Field(min_length=1, max_length=64)
    course_code: str = Field(min_length=1, max_length=32)
    course_name: str = Field(min_length=1, max_length=128)
    term: str = Field(pattern=r"^\d{4}-\d{4}-[123]$")
    credit: float | None = Field(default=None, ge=0, le=30)
    teaching_unit_code: str | None = Field(default=None, max_length=64)
    teaching_unit_name: str | None = Field(default=None, max_length=128)
    textbooks: list[CatalogTextbookIn] = Field(default_factory=list, max_length=20)
    warnings: list[str] = Field(default_factory=list, max_length=20)

    @field_validator(
        "external_id",
        "lesson_code",
        "course_code",
        "course_name",
        mode="before",
    )
    @classmethod
    def clean_required_fields(cls, value: str) -> str:
        return normalize_display_text(value)

    @field_validator("teaching_unit_code", "teaching_unit_name", mode="before")
    @classmethod
    def clean_optional_unit_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = normalize_display_text(value)
        return cleaned or None

    @model_validator(mode="after")
    def validate_semantics(self) -> "CatalogRecordIn":
        expected_code = normalize_course_code(self.lesson_code)
        if self.course_code != expected_code:
            raise ValueError("course_code 必须是 lesson_code 的规范化父课程号")
        if bool(self.teaching_unit_code) != bool(self.teaching_unit_name):
            raise ValueError("开课单位代码与名称必须同时提供或同时为空")
        return self


class NwpuCaptureRecordIn(CatalogRecordIn):
    """采集协议额外保留教务下拉框中的原始学期显示文本。"""

    textbooks: list[CatalogTextbookIn] = Field(default_factory=list, max_length=0)
    raw_term: str = Field(min_length=1, max_length=128)

    @field_validator("raw_term", mode="before")
    @classmethod
    def clean_raw_term(cls, value: str) -> str:
        return normalize_display_text(value)

    @model_validator(mode="after")
    def validate_capture_semantics(self) -> "NwpuCaptureRecordIn":
        if self.textbooks:
            raise ValueError("课程目录采集协议不接受教材数据")
        if _normalize_raw_term(self.raw_term) != self.term:
            raise ValueError("raw_term 必须能规范化为同一条记录的 term")
        return self

    def to_catalog_record(self) -> CatalogRecordIn:
        return CatalogRecordIn.model_validate(self.model_dump(exclude={"raw_term"}))


def _textbook_signature(item: CatalogTextbookIn) -> tuple[str, str, str, str]:
    return (
        normalize_search_text(item.title),
        normalize_optional_text(item.author),
        normalize_optional_text(item.publisher),
        normalize_optional_text(item.edition),
    )


def _has_explicit_metadata_difference(
    left: tuple[str, str, str, str], right: tuple[str, str, str, str]
) -> bool:
    return any(
        left_value and right_value and left_value != right_value
        for left_value, right_value in zip(left[1:], right[1:], strict=True)
    )


def _normalize_batch_textbooks(records: list[CatalogRecordIn]) -> None:
    """消除批内顺序差异，并在写库前阻断不可靠的教材关系。"""
    entries = [
        (record, item, _textbook_signature(item)) for record in records for item in record.textbooks
    ]
    isbn_signatures: dict[str, tuple[str, str, str, str]] = {}
    signature_isbns: dict[tuple[str, str, str, str], set[str]] = {}
    for _record, item, signature in entries:
        if not item.isbn:
            continue
        existing_signature = isbn_signatures.setdefault(item.isbn, signature)
        if existing_signature != signature:
            raise ValueError("同批同 ISBN 的教材元数据必须一致")
        signature_isbns.setdefault(signature, set()).add(item.isbn)

    for signature, isbns in signature_isbns.items():
        if len(isbns) > 1:
            raise ValueError("同批相同教材元数据不能对应多个 ISBN")
        isbn = next(iter(isbns))
        for _record, item, item_signature in entries:
            if item_signature == signature and item.isbn is None:
                item.isbn = isbn

    by_title: dict[str, list[tuple[CatalogTextbookIn, tuple[str, str, str, str]]]] = {}
    for _record, item, signature in entries:
        by_title.setdefault(signature[0], []).append((item, signature))
    for same_title in by_title.values():
        for index, (left_item, left_signature) in enumerate(same_title):
            for right_item, right_signature in same_title[index + 1 :]:
                if left_signature == right_signature:
                    continue
                if left_item.isbn and right_item.isbn and left_item.isbn != right_item.isbn:
                    if _has_explicit_metadata_difference(left_signature, right_signature):
                        continue
                elif _has_explicit_metadata_difference(left_signature, right_signature):
                    continue
                raise ValueError("同批同名教材缺少可靠消歧字段")

    for record in records:
        identities: set[tuple[str, ...]] = set()
        for item in record.textbooks:
            signature = _textbook_signature(item)
            identity = ("isbn", item.isbn) if item.isbn else ("metadata", *signature)
            if identity in identities:
                raise ValueError("同一教学班不得重复关联同一本教材")
            identities.add(identity)


class CatalogPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal[CATALOG_SCHEMA_VERSION]
    source: str = Field(min_length=1, max_length=64)
    exported_at: datetime
    terms: list[str] = Field(min_length=1, max_length=12)
    records: list[CatalogRecordIn] = Field(max_length=100_000)

    _validate_exported_at = field_validator("exported_at")(_require_timezone)

    @model_validator(mode="after")
    def validate_snapshot(self) -> "CatalogPayload":
        if len(set(self.terms)) != len(self.terms):
            raise ValueError("terms 不得重复")
        invalid_terms = [term for term in self.terms if not _is_term(term)]
        if invalid_terms:
            raise ValueError("terms 包含格式无效的学期")
        keys: set[tuple[str, str]] = set()
        course_names: dict[str, str] = {}
        teaching_unit_names: dict[str, str] = {}
        for record in self.records:
            if record.term not in self.terms:
                raise ValueError("record.term 必须包含在顶层 terms 中")
            key = (record.term, record.external_id)
            if key in keys:
                raise ValueError("同一文件中教学班键重复")
            keys.add(key)
            existing_name = course_names.setdefault(record.course_code, record.course_name)
            if existing_name != record.course_name:
                raise ValueError("同批同 course_code 的 course_name 必须一致")
            if record.teaching_unit_code:
                existing_unit_name = teaching_unit_names.setdefault(
                    record.teaching_unit_code, record.teaching_unit_name or ""
                )
                if existing_unit_name != record.teaching_unit_name:
                    raise ValueError("同批同 teaching_unit_code 的 teaching_unit_name 必须一致")
        _normalize_batch_textbooks(self.records)
        return self


class NwpuCapturePayload(BaseModel):
    """采集器原始输出；必须显式转换后才能进入机器导入。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal[CAPTURE_SCHEMA_VERSION]
    source: Literal["nwpu_jwxt"]
    exported_at: datetime
    terms: list[str] = Field(min_length=4, max_length=4)
    records: list[NwpuCaptureRecordIn] = Field(max_length=100_000)

    _validate_exported_at = field_validator("exported_at")(_require_timezone)

    @model_validator(mode="after")
    def validate_capture(self) -> "NwpuCapturePayload":
        catalog = CatalogPayload(
            schema_version=CATALOG_SCHEMA_VERSION,
            source=self.source,
            exported_at=self.exported_at,
            terms=self.terms,
            records=[record.to_catalog_record() for record in self.records],
        )
        if len(catalog.terms) != 4:
            raise ValueError("教务采集必须严格覆盖四个学期")
        if not _capture_terms_are_contiguous(catalog.terms):
            raise ValueError("教务采集的四个学期必须按时间连续排列")
        record_terms = {record.term for record in self.records}
        if any(term not in record_terms for term in catalog.terms):
            raise ValueError("教务采集的每个学期必须至少包含一条记录")
        return self


class TeachingUnitMapItem(BaseModel):
    """一条经人工审查的开课单位到学院映射。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source: str = Field(min_length=1, max_length=64)
    source_code: str = Field(min_length=1, max_length=64)
    source_name: str = Field(min_length=1, max_length=128)
    college_code: str = Field(min_length=1, max_length=16)


class TeachingUnitMapPayload(BaseModel):
    """只接受版本化、精确匹配的显式学院映射。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal[TEACHING_UNIT_MAP_SCHEMA_VERSION]
    items: list[TeachingUnitMapItem] = Field(default_factory=list, max_length=10_000)

    @model_validator(mode="after")
    def validate_unique_keys(self) -> "TeachingUnitMapPayload":
        keys: set[tuple[str, str]] = set()
        for item in self.items:
            key = (item.source, item.source_code)
            if key in keys:
                raise ValueError("开课单位映射中的 source + source_code 不得重复")
            keys.add(key)
        return self


class CatalogImportStats(BaseModel):
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    deactivated: int = 0
    skipped: int = 0
    conflicts: int = 0
    errors: int = 0


class CatalogConflict(BaseModel):
    kind: str
    key: str
    message: str


class CatalogImportReport(BaseModel):
    mode: Literal["dry-run", "import"]
    batch_id: str | None = None
    input_sha256: str | None = None
    stats: CatalogImportStats = Field(default_factory=CatalogImportStats)
    details: dict[str, int] = Field(default_factory=dict)
    conflicts: list[CatalogConflict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _is_term(value: str) -> bool:
    parts = value.split("-")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return False
    start, end, semester = map(int, parts)
    return end == start + 1 and semester in {1, 2, 3}


def _capture_terms_are_contiguous(terms: list[str]) -> bool:
    parsed = [tuple(map(int, term.split("-"))) for term in terms]
    for previous, current in zip(parsed, parsed[1:], strict=False):
        previous_start, _previous_end, previous_semester = previous
        current_start, _current_end, current_semester = current
        same_year_next = (
            current_start == previous_start and current_semester == previous_semester + 1
        )
        next_year_first = (
            current_start == previous_start + 1
            and current_semester == 1
            and previous_semester in {2, 3}
        )
        if not (same_year_next or next_year_first):
            return False
    return True


def validation_errors(exc: Exception) -> list[dict[str, Any]]:
    """把 Pydantic 错误收敛为可安全输出的字段定位。"""
    errors = getattr(exc, "errors", None)
    if not callable(errors):
        return [{"loc": [], "message": str(exc)}]
    return [
        {"loc": list(item["loc"]), "message": item["msg"]}
        for item in errors(include_url=False, include_input=False)
    ]
