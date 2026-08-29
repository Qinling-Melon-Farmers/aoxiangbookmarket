"""Phase 4 课程目录校验、预演、导入和搜索测试。"""

import json
import os
from copy import deepcopy
from pathlib import Path

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.errors import Conflict, NotFound
from app.db.base import Base
from app.models.college import College
from app.models.course import (
    CatalogImportRun,
    Course,
    CourseAlias,
    CourseOffering,
    OfferingTextbook,
    TeachingUnit,
    Textbook,
)
from app.schemas.course_import import (
    CatalogPayload,
    NwpuCapturePayload,
    TeachingUnitMapPayload,
)
from app.services import course_import_service, search_service
from app.services.course_import_service import (
    build_review_workbook,
    convert_capture_file,
    dry_run_catalog,
    file_sha256,
    import_catalog,
    load_catalog,
)
from app.services.teaching_unit_map_service import load_teaching_unit_map
from app.services.textbook_service import resolve_or_create

FIXTURE = Path(__file__).parent / "fixtures" / "course_catalog_v1.json"
CAPTURE_FIXTURE = Path(__file__).parent / "fixtures" / "course_capture_v1.json"


@pytest.fixture
def payload_data() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
async def catalog_db(tmp_path):
    database_url = os.environ.get(
        "TEST_DATABASE_URL",
        f"sqlite+aiosqlite:///{(tmp_path / 'catalog.db').as_posix()}",
    )
    engine = create_async_engine(database_url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_catalog_tests_use_requested_database_backend(catalog_db):
    requested = os.environ.get("TEST_DATABASE_URL")
    expected = make_url(requested).get_backend_name() if requested else "sqlite"
    assert catalog_db.bind.dialect.name == expected


def test_validate_catalog_and_workbook(tmp_path):
    payload = load_catalog(FIXTURE)
    assert payload.records[0].course_code == "U14M11003"
    output = tmp_path / "review.xlsx"
    assert build_review_workbook(payload, output) == output
    assert output.stat().st_size > 0
    workbook = load_workbook(output, data_only=False)
    assert workbook.sheetnames == ["课程目录", "问题报告"]
    assert workbook["问题报告"].max_row == 1


def test_workbook_neutralizes_formula_cells(tmp_path, payload_data):
    payload_data["records"][0]["course_name"] = '=HYPERLINK("https://invalid")'
    payload_data["records"][0]["warnings"] = ['=HYPERLINK("https://invalid")']
    payload = CatalogPayload.model_validate(payload_data)
    output = tmp_path / "safe-review.xlsx"
    build_review_workbook(payload, output)
    workbook = load_workbook(output, data_only=False)
    cell = workbook.active["E2"]
    assert cell.data_type == "s"
    assert cell.value.startswith("'=")
    warning_cell = workbook["问题报告"]["F2"]
    assert warning_cell.data_type == "s"
    assert warning_cell.value.startswith("'=")


def test_capture_requires_explicit_conversion(tmp_path):
    with pytest.raises(ValidationError):
        load_catalog(CAPTURE_FIXTURE)
    output = tmp_path / "catalog.json"
    payload = convert_capture_file(CAPTURE_FIXTURE, output)
    assert payload.schema_version == "aoxiang-catalog-v1"
    converted = json.loads(output.read_text(encoding="utf-8"))
    assert "raw_term" not in converted["records"][0]
    assert len(load_catalog(output).records) == 4


def test_capture_rejects_textbooks_and_mismatched_raw_term(payload_data):
    capture_data = json.loads(CAPTURE_FIXTURE.read_text(encoding="utf-8"))
    assert all(record["textbooks"] == [] for record in capture_data["records"])

    with_textbook = deepcopy(capture_data)
    with_textbook["records"][0]["textbooks"] = deepcopy(payload_data["records"][0]["textbooks"])
    with pytest.raises(ValidationError, match="textbooks"):
        NwpuCapturePayload.model_validate(with_textbook)

    mismatched_term = deepcopy(capture_data)
    mismatched_term["records"][0]["raw_term"] = "2025-2026学年第一学期"
    with pytest.raises(ValidationError, match="raw_term"):
        NwpuCapturePayload.model_validate(mismatched_term)


def test_file_hash_preserves_raw_whitespace_changes(tmp_path, payload_data):
    compact = tmp_path / "compact.json"
    pretty = tmp_path / "pretty.json"
    compact.write_text(json.dumps(payload_data, ensure_ascii=False), encoding="utf-8")
    pretty.write_text(json.dumps(payload_data, ensure_ascii=False, indent=2), encoding="utf-8")
    assert load_catalog(compact) == load_catalog(pretty)
    assert file_sha256(compact) != file_sha256(pretty)


def test_exported_at_requires_timezone(payload_data):
    payload_data["exported_at"] = "2026-08-29T12:00:00"
    with pytest.raises(ValidationError, match="exported_at"):
        CatalogPayload.model_validate(payload_data)


def test_load_teaching_unit_map_is_strict_and_versioned(tmp_path):
    path = tmp_path / "unit-map.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "aoxiang-teaching-unit-map-v1",
                "items": [
                    {
                        "source": "nwpu_jwxt",
                        "source_code": "MATH",
                        "source_name": "数学与统计学院",
                        "college_code": "MATH",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert load_teaching_unit_map(path).items[0].college_code == "MATH"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["schema_version"] = "1.0"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_teaching_unit_map(path)


def test_validate_rejects_unknown_or_duplicate_fields(payload_data):
    unsafe = deepcopy(payload_data)
    unsafe["records"][0]["teacher"] = "不应采集"
    with pytest.raises(ValidationError):
        CatalogPayload.model_validate(unsafe)

    duplicate = deepcopy(payload_data)
    duplicate["records"].append(deepcopy(duplicate["records"][0]))
    with pytest.raises(ValidationError, match="教学班键重复"):
        CatalogPayload.model_validate(duplicate)


def test_validate_rejects_non_parent_course_code(payload_data):
    payload_data["records"][0]["course_code"] = "U14M11003.01"
    with pytest.raises(ValidationError, match="规范化父课程号"):
        CatalogPayload.model_validate(payload_data)


def test_validate_rejects_malformed_isbn(payload_data):
    payload_data["records"][0]["textbooks"][0]["isbn"] += "abc"
    with pytest.raises(ValidationError, match="ISBN 校验位无效"):
        CatalogPayload.model_validate(payload_data)


def test_validate_normalizes_exact_batch_textbook_identity(payload_data):
    second = deepcopy(payload_data["records"][0])
    second["external_id"] = "fixture-1002"
    second["lesson_code"] = "U14M11003.02"
    second["textbooks"][0]["isbn"] = None
    payload_data["records"].append(second)

    payload = CatalogPayload.model_validate(payload_data)
    assert {record.textbooks[0].isbn for record in payload.records} == {"9787040589818"}


def test_validate_rejects_inconsistent_or_duplicate_batch_textbooks(payload_data):
    duplicate = deepcopy(payload_data)
    duplicate["records"][0]["textbooks"].append(deepcopy(duplicate["records"][0]["textbooks"][0]))
    with pytest.raises(ValidationError, match="不得重复关联"):
        CatalogPayload.model_validate(duplicate)

    conflicting_isbn = deepcopy(payload_data)
    second = deepcopy(conflicting_isbn["records"][0])
    second["external_id"] = "fixture-1002"
    second["lesson_code"] = "U14M11003.02"
    second["textbooks"][0]["author"] = "批内冲突作者"
    conflicting_isbn["records"].append(second)
    with pytest.raises(ValidationError, match="同 ISBN 的教材元数据必须一致"):
        CatalogPayload.model_validate(conflicting_isbn)

    ambiguous = deepcopy(payload_data)
    second = deepcopy(ambiguous["records"][0])
    second["external_id"] = "fixture-1002"
    second["lesson_code"] = "U14M11003.02"
    second["textbooks"][0].update(
        {"isbn": None, "author": None, "publisher": None, "edition": None}
    )
    ambiguous["records"].append(second)
    with pytest.raises(ValidationError, match="缺少可靠消歧字段"):
        CatalogPayload.model_validate(ambiguous)


@pytest.mark.asyncio
async def test_dry_run_and_apply_agree_for_repeated_batch_textbook(catalog_db, payload_data):
    second = deepcopy(payload_data["records"][0])
    second["external_id"] = "fixture-1002"
    second["lesson_code"] = "U14M11003.02"
    second["textbooks"][0]["isbn"] = None
    payload_data["records"].append(second)
    payload = CatalogPayload.model_validate(payload_data)

    preview = await dry_run_catalog(catalog_db, payload)
    applied = await import_catalog(catalog_db, payload)
    for key in (
        "textbooks_added",
        "textbooks_unchanged",
        "textbook_links_added",
        "textbook_links_unchanged",
    ):
        assert preview.details.get(key, 0) == applied.details.get(key, 0)
    assert (await catalog_db.execute(select(func.count()).select_from(Textbook))).scalar_one() == 1
    assert (
        await catalog_db.execute(select(func.count()).select_from(OfferingTextbook))
    ).scalar_one() == 2


@pytest.mark.asyncio
async def test_dry_run_plans_existing_isbn_upgrade_once(catalog_db, payload_data):
    book_data = payload_data["records"][0]["textbooks"][0]
    catalog_db.add(
        Textbook(
            title=book_data["title"],
            isbn=None,
            author=book_data["author"],
            publisher=book_data["publisher"],
            edition=book_data["edition"],
        )
    )
    await catalog_db.commit()
    second = deepcopy(payload_data["records"][0])
    second["external_id"] = "fixture-1002"
    second["lesson_code"] = "U14M11003.02"
    payload_data["records"].append(second)
    payload = CatalogPayload.model_validate(payload_data)

    preview = await dry_run_catalog(catalog_db, payload)
    applied = await import_catalog(catalog_db, payload)
    assert preview.details["textbooks_updated"] == 1
    assert preview.details["textbooks_unchanged"] == 1
    assert applied.details["textbooks_updated"] == 1
    assert applied.details["textbooks_unchanged"] == 1


@pytest.mark.asyncio
async def test_dry_run_does_not_write(catalog_db, payload_data):
    payload = CatalogPayload.model_validate(payload_data)
    report = await dry_run_catalog(catalog_db, payload)
    assert report.mode == "dry-run"
    assert report.details["courses_added"] == 1
    assert (await catalog_db.execute(select(func.count()).select_from(Course))).scalar_one() == 0


@pytest.mark.asyncio
async def test_sqlite_import_lock_fails_fast(catalog_db, payload_data):
    if catalog_db.bind.dialect.name != "sqlite":
        pytest.skip("仅验证 SQLite 进程锁")
    assert course_import_service._SQLITE_IMPORT_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(Conflict, match="导入任务正在运行"):
            await import_catalog(catalog_db, CatalogPayload.model_validate(payload_data))
    finally:
        course_import_service._SQLITE_IMPORT_LOCK.release()


@pytest.mark.asyncio
async def test_shared_textbook_resolver_uses_app_errors(catalog_db):
    with pytest.raises(NotFound):
        await resolve_or_create(catalog_db, textbook_id=999999)
    with pytest.raises(Conflict):
        await resolve_or_create(catalog_db)
    with pytest.raises(Conflict):
        await resolve_or_create(catalog_db, inline={"title": "   "})

    textbook = await resolve_or_create(
        catalog_db,
        inline={"title": "  高等数学  ", "edition": "第八版"},
    )
    assert textbook.normalized_title


@pytest.mark.asyncio
async def test_import_is_idempotent_and_deactivates_missing_covered_offerings(
    catalog_db, payload_data
):
    payload = CatalogPayload.model_validate(payload_data)
    first = await import_catalog(catalog_db, payload)
    assert first.details["courses_added"] == 1
    assert first.details["offerings_added"] == 1
    assert first.details["textbooks_added"] == 1
    assert first.details["textbook_links_added"] == 1
    unit = (await catalog_db.execute(select(TeachingUnit))).scalar_one()
    assert unit.college_id is None

    second = await import_catalog(catalog_db, payload)
    assert second.details["offerings_unchanged"] == 1
    assert second.details["textbook_links_unchanged"] == 1
    assert (await catalog_db.execute(select(func.count()).select_from(Course))).scalar_one() == 1
    assert (
        await catalog_db.execute(select(func.count()).select_from(CourseOffering))
    ).scalar_one() == 1
    assert (
        await catalog_db.execute(select(func.count()).select_from(CatalogImportRun))
    ).scalar_one() == 1

    course = (await catalog_db.execute(select(Course))).scalar_one()
    missing = CourseOffering(
        course_id=course.id,
        source=payload.source,
        external_id="fixture-missing",
        lesson_code="U14M11003.99",
        term=payload.records[0].term,
        credit=5.5,
        active=True,
    )
    catalog_db.add(missing)
    await catalog_db.commit()
    deactivation_preview = await dry_run_catalog(catalog_db, payload)
    assert deactivation_preview.stats.deactivated == 1
    assert missing.active is True
    deactivation_report = await import_catalog(catalog_db, payload)
    assert deactivation_report.stats.deactivated == 1
    await catalog_db.refresh(missing)
    assert missing.active is False

    without_book_data = deepcopy(payload_data)
    without_book_data["records"][0]["textbooks"] = []
    without_book = await import_catalog(
        catalog_db, CatalogPayload.model_validate(without_book_data)
    )
    assert without_book.details.get("textbook_links_removed", 0) == 0
    assert (
        await catalog_db.execute(select(func.count()).select_from(OfferingTextbook))
    ).scalar_one() == 1

    empty_data = deepcopy(payload_data)
    empty_data["records"] = []
    empty_payload = CatalogPayload.model_validate(empty_data)
    preview = await dry_run_catalog(catalog_db, empty_payload)
    assert preview.stats.deactivated == 0
    report = await import_catalog(catalog_db, empty_payload)
    assert report.stats.deactivated == 0
    active_offering = (
        await catalog_db.execute(
            select(CourseOffering).where(CourseOffering.external_id == "fixture-1001")
        )
    ).scalar_one()
    assert active_offering.active is True


@pytest.mark.asyncio
async def test_teaching_unit_college_mapping_requires_exact_reviewed_match(
    catalog_db, payload_data
):
    college = College(code="MATH", name="数学与统计学院")
    catalog_db.add(college)
    await catalog_db.commit()
    unit_record = payload_data["records"][0]
    mapping_data = {
        "schema_version": "aoxiang-teaching-unit-map-v1",
        "items": [
            {
                "source": payload_data["source"],
                "source_code": unit_record["teaching_unit_code"],
                "source_name": unit_record["teaching_unit_name"],
                "college_code": "MATH",
            }
        ],
    }
    mapping = TeachingUnitMapPayload.model_validate(mapping_data)
    payload = CatalogPayload.model_validate(payload_data)

    preview = await dry_run_catalog(catalog_db, payload, teaching_unit_map=mapping)
    assert preview.stats.conflicts == 0
    await import_catalog(catalog_db, payload, teaching_unit_map=mapping)
    unit = (await catalog_db.execute(select(TeachingUnit))).scalar_one()
    assert unit.college_id == college.id

    mapping_data["items"][0]["source_name"] = "过期单位名称"
    stale_mapping = TeachingUnitMapPayload.model_validate(mapping_data)
    blocked = await dry_run_catalog(catalog_db, payload, teaching_unit_map=stale_mapping)
    assert blocked.stats.conflicts == 1
    assert blocked.conflicts[0].kind == "teaching_unit_map_name"
    with pytest.raises(Conflict):
        await import_catalog(catalog_db, payload, teaching_unit_map=stale_mapping)

    mapping_data["items"][0]["source_name"] = unit_record["teaching_unit_name"]
    mapping_data["items"][0]["college_code"] = "MISSING"
    missing_college = await dry_run_catalog(
        catalog_db,
        payload,
        teaching_unit_map=TeachingUnitMapPayload.model_validate(mapping_data),
    )
    assert missing_college.stats.conflicts == 1
    assert missing_college.conflicts[0].kind == "teaching_unit_map_college"


def test_validate_rejects_conflicting_course_names(payload_data):
    second = deepcopy(payload_data["records"][0])
    second["external_id"] = "fixture-1002"
    second["lesson_code"] = "U14M11003.02"
    second["course_name"] = "冲突课程名"
    payload_data["records"].append(second)
    with pytest.raises(ValidationError, match="course_name 必须一致"):
        CatalogPayload.model_validate(payload_data)


def test_validate_rejects_conflicting_teaching_unit_names(payload_data):
    second = deepcopy(payload_data["records"][0])
    second["external_id"] = "fixture-1002"
    second["lesson_code"] = "U14M11003.02"
    second["teaching_unit_name"] = "同代码的另一单位名称"
    payload_data["records"].append(second)

    with pytest.raises(ValidationError, match="teaching_unit_name 必须一致"):
        CatalogPayload.model_validate(payload_data)


@pytest.mark.asyncio
async def test_import_preserves_existing_course_name_and_reports_conflict(catalog_db, payload_data):
    catalog_db.add(Course(course_code="U14M11003", name="人工课程名"))
    await catalog_db.commit()
    report = await import_catalog(catalog_db, CatalogPayload.model_validate(payload_data))
    course = (await catalog_db.execute(select(Course))).scalar_one()
    assert course.name == "人工课程名"
    assert report.stats.conflicts == 0
    assert report.details["course_name_warnings"] == 1


@pytest.mark.asyncio
async def test_ambiguous_textbook_blocks_only_relation(catalog_db, payload_data):
    for edition in ("第一版", "第二版"):
        catalog_db.add(
            Textbook(
                title="高等数学 第八版 上册",
                author="不同作者",
                publisher="测试出版社",
                edition=edition,
            )
        )
    await catalog_db.commit()
    book = payload_data["records"][0]["textbooks"][0]
    book.update({"isbn": None, "author": None, "publisher": None, "edition": None})
    preview = await dry_run_catalog(catalog_db, CatalogPayload.model_validate(payload_data))
    assert preview.details["textbook_links_skipped"] == 1
    with pytest.raises(Conflict, match="阻断冲突"):
        await import_catalog(catalog_db, CatalogPayload.model_validate(payload_data))
    assert (
        await catalog_db.execute(select(func.count()).select_from(OfferingTextbook))
    ).scalar_one() == 0


@pytest.mark.asyncio
async def test_unique_title_with_missing_metadata_is_ambiguous(catalog_db, payload_data):
    existing = Textbook(
        title="高等数学 第八版 上册",
        author="已有作者",
        publisher="已有出版社",
        edition="第八版",
    )
    catalog_db.add(existing)
    await catalog_db.commit()
    book = payload_data["records"][0]["textbooks"][0]
    book.update({"isbn": None, "author": None, "publisher": None, "edition": None})

    preview = await dry_run_catalog(catalog_db, CatalogPayload.model_validate(payload_data))
    assert preview.details["textbook_links_skipped"] == 1
    with pytest.raises(Conflict, match="阻断冲突"):
        await import_catalog(catalog_db, CatalogPayload.model_validate(payload_data))
    assert (await catalog_db.execute(select(func.count()).select_from(Textbook))).scalar_one() == 1


@pytest.mark.asyncio
async def test_same_title_with_conflicting_metadata_creates_distinct_textbooks(catalog_db):
    existing = Textbook(
        title="工程数学",
        author="作者甲",
        publisher="测试出版社",
        edition="第八版",
    )
    catalog_db.add(existing)
    await catalog_db.commit()

    different_edition = await resolve_or_create(
        catalog_db,
        inline={
            "title": "工程数学",
            "author": "作者甲",
            "publisher": "测试出版社",
            "edition": "第七版",
        },
    )
    different_author = await resolve_or_create(
        catalog_db,
        inline={
            "title": "工程数学",
            "author": "作者乙",
            "publisher": "测试出版社",
            "edition": "第八版",
        },
    )

    assert different_edition.id != existing.id
    assert different_author.id not in {existing.id, different_edition.id}
    assert (await catalog_db.execute(select(func.count()).select_from(Textbook))).scalar_one() == 3


@pytest.mark.asyncio
async def test_import_rolls_back_whole_batch(catalog_db, payload_data, monkeypatch):
    async def fail(*_args, **_kwargs):
        raise RuntimeError("fixture failure")

    monkeypatch.setattr(course_import_service, "_import_textbooks", fail)
    with pytest.raises(RuntimeError, match="fixture failure"):
        await import_catalog(catalog_db, CatalogPayload.model_validate(payload_data))
    assert (await catalog_db.execute(select(func.count()).select_from(Course))).scalar_one() == 0
    assert (
        await catalog_db.execute(select(func.count()).select_from(TeachingUnit))
    ).scalar_one() == 0


@pytest.mark.asyncio
async def test_late_import_conflict_rolls_back_whole_batch(catalog_db, payload_data, monkeypatch):
    async def add_late_conflict(_db, _payload, record, _offering, report):
        course_import_service._conflict(
            report,
            "late_fixture_conflict",
            f"{record.term}/{record.external_id}",
            "测试事务末尾冲突",
        )

    monkeypatch.setattr(course_import_service, "_import_textbooks", add_late_conflict)
    with pytest.raises(Conflict, match="整批已回滚"):
        await import_catalog(catalog_db, CatalogPayload.model_validate(payload_data))

    for model in (CatalogImportRun, Course, TeachingUnit, CourseOffering):
        assert (await catalog_db.execute(select(func.count()).select_from(model))).scalar_one() == 0


@pytest.mark.asyncio
async def test_course_alias_search_aggregates_offering_textbooks(catalog_db):
    course = Course(course_code="U14M11003", name="高等数学")
    unit = TeachingUnit(source="fixture", source_code="MATH", name="数学学院")
    textbook = Textbook(title="高等数学上册", edition="第八版")
    legacy_textbook = Textbook(title="不应公开的旧聚合教材")
    catalog_db.add_all([course, unit, textbook, legacy_textbook])
    await catalog_db.flush()
    catalog_db.add(CourseAlias(course_id=course.id, alias="高数", source="reviewed_seed"))
    offering = CourseOffering(
        course_id=course.id,
        teaching_unit_id=unit.id,
        source="fixture",
        external_id="1",
        lesson_code="U14M11003.01",
        term="2025-2026-1",
        credit=5.5,
        active=True,
    )
    catalog_db.add(offering)
    await catalog_db.flush()
    legacy_offering = CourseOffering(
        course_id=course.id,
        source="legacy",
        external_id="legacy:1",
        lesson_code="U14M11003",
        term="legacy",
        credit=None,
        active=True,
    )
    catalog_db.add(legacy_offering)
    await catalog_db.flush()
    catalog_db.add_all(
        [
            OfferingTextbook(
                offering_id=offering.id,
                textbook_id=textbook.id,
                source="fixture",
            ),
            OfferingTextbook(
                offering_id=legacy_offering.id,
                textbook_id=legacy_textbook.id,
                source="legacy",
            ),
        ]
    )
    await catalog_db.commit()

    rows, total = await search_service.search_courses(catalog_db, "高数")
    assert total == 1
    assert rows[0].available_terms == ["2025-2026-1"]
    assert rows[0].latest_term == "2025-2026-1"
    assert [item.title for item in rows[0].textbooks] == ["高等数学上册"]

    offerings, offering_total = await search_service.list_course_offerings(
        catalog_db, course.id, term_key="2025-2026-1"
    )
    assert offering_total == 1
    assert offerings[0].teaching_unit.name == "数学学院"

    legacy_rows, legacy_total = await search_service.list_course_offerings(
        catalog_db, course.id, term_key="legacy"
    )
    assert legacy_total == 0
    assert legacy_rows == []


@pytest.mark.asyncio
async def test_search_special_only_queries_do_not_expand_and_formatted_isbn_matches(catalog_db):
    catalog_db.add_all(
        [
            Course(course_code="SAFE1001", name="安全搜索课程"),
            Textbook(title="安全搜索教材", isbn="9787040589818"),
        ]
    )
    await catalog_db.commit()

    for query in ("   ", "%", "_", "\\"):
        course_rows, course_total = await search_service.search_courses(catalog_db, query)
        textbook_rows, textbook_total = await search_service.search_textbooks(catalog_db, query)
        assert course_total == 0
        assert course_rows == []
        assert textbook_total == 0
        assert textbook_rows == []

    textbook_rows, textbook_total = await search_service.search_textbooks(
        catalog_db, "978-7-04-058981-8"
    )
    assert textbook_total == 1
    assert textbook_rows[0][0].isbn == "9787040589818"


@pytest.mark.asyncio
async def test_course_search_order_is_exact_then_prefix_then_contains(catalog_db):
    catalog_db.add_all(
        [
            Course(course_code="MATH1003", name="大学高等数学概论"),
            Course(course_code="MATH1002", name="高等数学进阶"),
            Course(course_code="MATH1001", name="高等数学"),
        ]
    )
    await catalog_db.commit()

    rows, total = await search_service.search_courses(catalog_db, "高等数学")
    assert total == 3
    assert [row.course.course_code for row in rows] == [
        "MATH1001",
        "MATH1002",
        "MATH1003",
    ]
