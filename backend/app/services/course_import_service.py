"""课程目录快照的校验、审查工作簿、预演与事务导入。"""

import hashlib
import json
import threading
import uuid
from collections.abc import Iterable
from contextlib import asynccontextmanager
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict
from app.core.text_normalization import normalize_optional_text
from app.models.college import College
from app.models.course import (
    CatalogImportRun,
    Course,
    CourseOffering,
    OfferingTextbook,
    TeachingUnit,
    Textbook,
)
from app.schemas.course_import import (
    CATALOG_SCHEMA_VERSION,
    CatalogConflict,
    CatalogImportReport,
    CatalogPayload,
    CatalogRecordIn,
    CatalogTextbookIn,
    NwpuCapturePayload,
    TeachingUnitMapPayload,
)
from app.services.textbook_service import (
    find_matching_textbook,
    normalize_textbook_identity,
)

_SQLITE_IMPORT_LOCK = threading.Lock()
_POSTGRES_IMPORT_LOCK_KEY = 7_123_867_424_004_001_004


def load_catalog(path: Path) -> CatalogPayload:
    """只接受 UTF-8 JSON；不对未知 schema 做猜测兼容。"""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("课程目录必须是 UTF-8 JSON") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 格式无效：第 {exc.lineno} 行第 {exc.colno} 列") from exc
    return CatalogPayload.model_validate(data)


def validate_catalog(path: Path) -> CatalogPayload:
    return load_catalog(path)


def file_sha256(path: Path) -> str:
    """计算原始输入字节哈希，保留空白和编码层面的变化。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_capture(path: Path) -> NwpuCapturePayload:
    """读取严格的教务采集协议，不接受导入协议冒充。"""
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise ValueError("教务采集文件必须是 UTF-8 JSON") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 格式无效：第 {exc.lineno} 行第 {exc.colno} 列") from exc
    return NwpuCapturePayload.model_validate(data)


def convert_capture(capture: NwpuCapturePayload) -> CatalogPayload:
    """仅做协议收窄与版本转换，不猜测或补全缺失数据。"""
    return CatalogPayload(
        schema_version=CATALOG_SCHEMA_VERSION,
        source=capture.source,
        exported_at=capture.exported_at,
        terms=capture.terms,
        records=[record.to_catalog_record() for record in capture.records],
    )


def convert_capture_file(input_path: Path, output_path: Path) -> CatalogPayload:
    payload = convert_capture(load_capture(input_path))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(payload.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    return payload


def build_review_workbook(payload: CatalogPayload, output: Path) -> Path:
    """生成只用于人工查看的 xlsx，不提供反向导入能力。"""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    output.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "课程目录"
    headers = [
        "学期",
        "教学班ID",
        "完整教学班代码",
        "父课程号",
        "课程名",
        "学分",
        "开课单位代码",
        "开课单位名称",
        "教材名称",
        "ISBN",
        "作者",
        "出版社",
        "版次",
        "采集警告数",
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for record in payload.records:
        textbooks = record.textbooks or [None]
        for textbook in textbooks:
            sheet.append(
                [
                    _xlsx_safe(value)
                    for value in (
                        record.term,
                        record.external_id,
                        record.lesson_code,
                        record.course_code,
                        record.course_name,
                        record.credit,
                        record.teaching_unit_code,
                        record.teaching_unit_name,
                        textbook.title if textbook else None,
                        textbook.isbn if textbook else None,
                        textbook.author if textbook else None,
                        textbook.publisher if textbook else None,
                        textbook.edition if textbook else None,
                        len(record.warnings),
                    )
                ]
            )
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    issue_sheet = workbook.create_sheet("问题报告")
    issue_headers = ["级别", "学期", "教学班ID", "完整教学班代码", "父课程号", "问题"]
    issue_sheet.append(issue_headers)
    for cell in issue_sheet[1]:
        cell.font = Font(bold=True)
    for record in payload.records:
        for warning in record.warnings:
            issue_sheet.append(
                [
                    _xlsx_safe(value)
                    for value in (
                        "警告",
                        record.term,
                        record.external_id,
                        record.lesson_code,
                        record.course_code,
                        warning,
                    )
                ]
            )
    issue_sheet.freeze_panes = "A2"
    issue_sheet.auto_filter.ref = issue_sheet.dimensions
    workbook.save(output)
    return output


def _xlsx_safe(value: object) -> object:
    """阻止教务文本在审查工作簿中被解释为公式。"""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


async def dry_run_catalog(
    db: AsyncSession,
    payload: CatalogPayload,
    *,
    input_sha256: str | None = None,
    teaching_unit_map: TeachingUnitMapPayload | None = None,
) -> CatalogImportReport:
    """读取现状并计算变化，不写数据库。"""
    report = CatalogImportReport(
        mode="dry-run", input_sha256=input_sha256 or _payload_sha256(payload)
    )
    courses = await _courses_by_code(db, {row.course_code for row in payload.records})
    units = await _units_by_key(db, payload)
    offerings = await _covered_offerings(db, payload)
    unit_college_ids = await _resolve_teaching_unit_colleges(db, payload, teaching_unit_map, report)
    planned_courses: set[str] = set()
    planned_units: set[tuple[str, str]] = set()
    planned_textbooks: set[object] = set()
    observed_offering_keys = {(record.term, record.external_id) for record in payload.records}
    terms_with_records = {record.term for record in payload.records}

    for record in payload.records:
        course = courses.get(record.course_code)
        if course is None and record.course_code not in planned_courses:
            _bump(report, "courses_added", "added")
            planned_courses.add(record.course_code)
        elif course is None:
            _bump(report, "courses_unchanged", "unchanged")
        elif course.name != record.course_name:
            _warning(
                report,
                "course_name_warnings",
                "现有稳定课程名与本批不同，已保留现值",
            )
        else:
            _bump(report, "courses_unchanged", "unchanged")

        if record.teaching_unit_code:
            unit = units.get((payload.source, record.teaching_unit_code))
            unit_key = (payload.source, record.teaching_unit_code)
            if unit is None and unit_key not in planned_units:
                _bump(report, "teaching_units_added", "added")
                planned_units.add(unit_key)
            elif unit is None:
                _bump(report, "teaching_units_unchanged", "unchanged")
            elif unit.name != record.teaching_unit_name or (
                unit_key in unit_college_ids and unit.college_id != unit_college_ids[unit_key]
            ):
                _bump(report, "teaching_units_updated", "updated")
            else:
                _bump(report, "teaching_units_unchanged", "unchanged")

        offering = offerings.get((record.term, record.external_id))
        if offering is None:
            _bump(report, "offerings_added", "added")
        elif (
            _offering_changed(offering, record, course, units, payload.source)
            or not offering.active
        ):
            _bump(report, "offerings_updated", "updated")
        else:
            _bump(report, "offerings_unchanged", "unchanged")

        for textbook in record.textbooks:
            await _plan_textbook(
                db,
                report,
                record,
                textbook,
                offering,
                planned_textbooks,
            )

    for key, offering in offerings.items():
        if (
            offering.active
            and offering.term in terms_with_records
            and key not in observed_offering_keys
        ):
            _bump(report, "offerings_deactivated", "deactivated")

    _add_warning_count(report, payload.records)
    return report


@asynccontextmanager
async def _sqlite_catalog_import_lock(db: AsyncSession):
    """SQLite 没有 advisory lock，开发模式用进程级非阻塞互斥。"""
    is_sqlite = db.get_bind().dialect.name == "sqlite"
    acquired = False
    if is_sqlite:
        acquired = _SQLITE_IMPORT_LOCK.acquire(blocking=False)
        if not acquired:
            raise Conflict("已有课程目录导入任务正在运行")
    try:
        yield
    finally:
        if acquired:
            _SQLITE_IMPORT_LOCK.release()


async def import_catalog(
    db: AsyncSession,
    payload: CatalogPayload,
    *,
    input_sha256: str | None = None,
    teaching_unit_map: TeachingUnitMapPayload | None = None,
) -> CatalogImportReport:
    """取得单导入器锁后，在一个数据库事务内幂等导入完整快照。"""
    async with _sqlite_catalog_import_lock(db):
        return await _import_catalog_locked(
            db,
            payload,
            input_sha256=input_sha256,
            teaching_unit_map=teaching_unit_map,
        )


async def _import_catalog_locked(
    db: AsyncSession,
    payload: CatalogPayload,
    *,
    input_sha256: str | None = None,
    teaching_unit_map: TeachingUnitMapPayload | None = None,
) -> CatalogImportReport:
    """在一个数据库事务内幂等导入完整快照。"""
    had_transaction = db.in_transaction()
    preview = await dry_run_catalog(
        db,
        payload,
        input_sha256=input_sha256,
        teaching_unit_map=teaching_unit_map,
    )
    if preview.stats.conflicts:
        if not had_transaction and db.in_transaction():
            await db.rollback()
        raise Conflict("目录存在阻断冲突；请先通过 workbook 审查并修正")
    if not had_transaction and db.in_transaction():
        await db.rollback()
    digest = input_sha256 or _payload_sha256(payload)
    report = CatalogImportReport(mode="import", batch_id=str(uuid.uuid4()), input_sha256=digest)
    transaction = db.begin_nested() if had_transaction else db.begin()
    async with transaction:
        if db.get_bind().dialect.name == "postgresql":
            acquired = (
                await db.execute(
                    text("SELECT pg_try_advisory_xact_lock(:lock_key)"),
                    {"lock_key": _POSTGRES_IMPORT_LOCK_KEY},
                )
            ).scalar_one()
            if not acquired:
                raise Conflict("已有课程目录导入任务正在运行")
            locked_preview = await dry_run_catalog(
                db,
                payload,
                input_sha256=input_sha256,
                teaching_unit_map=teaching_unit_map,
            )
            if locked_preview.stats.conflicts:
                raise Conflict("目录存在阻断冲突；请先通过 workbook 审查并修正")
        run = (
            await db.execute(
                select(CatalogImportRun).where(CatalogImportRun.input_sha256 == digest)
            )
        ).scalar_one_or_none()
        new_run = run is None
        if run is None:
            run = CatalogImportRun(
                batch_id=report.batch_id,
                source=payload.source,
                schema_version=payload.schema_version,
                exported_at=payload.exported_at,
                terms=payload.terms,
                input_sha256=digest,
                status="running",
                stats={},
            )
            db.add(run)
            await db.flush()
        else:
            report.batch_id = run.batch_id

        courses = await _courses_by_code(db, {record.course_code for record in payload.records})
        units = await _units_by_key(db, payload)
        offerings = await _covered_offerings(db, payload)
        unit_college_ids = await _resolve_teaching_unit_colleges(
            db, payload, teaching_unit_map, report
        )
        observed_offering_keys = {(record.term, record.external_id) for record in payload.records}
        terms_with_records = {record.term for record in payload.records}

        for record in payload.records:
            course = courses.get(record.course_code)
            if course is None:
                course = Course(
                    course_code=record.course_code,
                    name=record.course_name,
                )
                db.add(course)
                await db.flush()
                courses[record.course_code] = course
                _bump(report, "courses_added", "added")
            elif course.name != record.course_name:
                _warning(
                    report,
                    "course_name_warnings",
                    "现有稳定课程名与本批不同，已保留现值",
                )
            else:
                _bump(report, "courses_unchanged", "unchanged")

            unit = await _upsert_unit(db, payload, record, units, unit_college_ids, report)
            key = (record.term, record.external_id)
            offering = offerings.get(key)
            if offering is None:
                offering = CourseOffering(
                    course_id=course.id,
                    teaching_unit_id=unit.id if unit else None,
                    import_run_id=run.id,
                    source=payload.source,
                    external_id=record.external_id,
                    lesson_code=record.lesson_code,
                    term=record.term,
                    credit=record.credit,
                    active=True,
                )
                db.add(offering)
                await db.flush()
                offerings[key] = offering
                _bump(report, "offerings_added", "added")
            else:
                changed = (
                    _offering_changed(offering, record, course, units, payload.source)
                    or not offering.active
                )
                offering.course_id = course.id
                offering.teaching_unit_id = unit.id if unit else None
                offering.import_run_id = run.id
                offering.lesson_code = record.lesson_code
                offering.credit = record.credit
                offering.active = True
                _bump(
                    report,
                    "offerings_updated" if changed else "offerings_unchanged",
                    "updated" if changed else "unchanged",
                )

            await _import_textbooks(db, payload, record, offering, report)

        for key, offering in offerings.items():
            if (
                offering.active
                and offering.term in terms_with_records
                and key not in observed_offering_keys
            ):
                offering.active = False
                offering.import_run_id = run.id
                _bump(report, "offerings_deactivated", "deactivated")

        _add_warning_count(report, payload.records)
        if report.stats.conflicts or report.stats.errors:
            raise Conflict("目录导入期间出现阻断冲突，整批已回滚")
        if new_run:
            run.status = "completed"
            run.stats = report.stats.model_dump()
        await db.flush()
    return report


async def _upsert_unit(
    db: AsyncSession,
    payload: CatalogPayload,
    record: CatalogRecordIn,
    units: dict[tuple[str, str], TeachingUnit],
    unit_college_ids: dict[tuple[str, str], int],
    report: CatalogImportReport,
) -> TeachingUnit | None:
    if not record.teaching_unit_code or not record.teaching_unit_name:
        return None
    key = (payload.source, record.teaching_unit_code)
    mapped_college_id = unit_college_ids.get(key)
    unit = units.get(key)
    if unit is None:
        unit = TeachingUnit(
            source=payload.source,
            source_code=record.teaching_unit_code,
            name=record.teaching_unit_name,
            college_id=mapped_college_id,
        )
        db.add(unit)
        await db.flush()
        units[key] = unit
        _bump(report, "teaching_units_added", "added")
    elif unit.name != record.teaching_unit_name or (
        mapped_college_id is not None and unit.college_id != mapped_college_id
    ):
        unit.name = record.teaching_unit_name
        if mapped_college_id is not None:
            unit.college_id = mapped_college_id
        _bump(report, "teaching_units_updated", "updated")
    else:
        _bump(report, "teaching_units_unchanged", "unchanged")
    return unit


async def _import_textbooks(
    db: AsyncSession,
    payload: CatalogPayload,
    record: CatalogRecordIn,
    offering: CourseOffering,
    report: CatalogImportReport,
) -> None:
    link_rows = list(
        (
            await db.execute(
                select(OfferingTextbook).where(OfferingTextbook.offering_id == offering.id)
            )
        )
        .scalars()
        .all()
    )
    existing_links = {link.textbook_id for link in link_rows}
    for item in record.textbooks:
        identity = normalize_textbook_identity(
            title=item.title,
            isbn=item.isbn,
            author=item.author,
            publisher=item.publisher,
            edition=item.edition,
        )
        textbook, ambiguous = await find_matching_textbook(db, identity)
        if ambiguous:
            _conflict(
                report,
                "textbook_ambiguity",
                f"{record.term}/{record.external_id}",
                "同名教材缺少版次等消歧字段，已阻断关系",
            )
            _bump(report, "textbook_links_skipped", "skipped")
            continue
        if textbook is None:
            textbook = Textbook(
                title=item.title,
                normalized_title=identity.normalized_title,
                isbn=identity.isbn,
                author=item.author,
                publisher=item.publisher,
                edition=item.edition,
            )
            db.add(textbook)
            await db.flush()
            _bump(report, "textbooks_added", "added")
        else:
            if identity.isbn and textbook.isbn is None:
                textbook.isbn = identity.isbn
                _bump(report, "textbooks_updated", "updated")
            else:
                _bump(report, "textbooks_unchanged", "unchanged")
            _report_metadata_conflicts(report, textbook, item)
        if textbook.id in existing_links:
            _bump(report, "textbook_links_unchanged", "unchanged")
            continue
        db.add(
            OfferingTextbook(
                offering_id=offering.id,
                textbook_id=textbook.id,
                source=payload.source,
            )
        )
        existing_links.add(textbook.id)
        _bump(report, "textbook_links_added", "added")


async def _plan_textbook(
    db: AsyncSession,
    report: CatalogImportReport,
    record: CatalogRecordIn,
    item: CatalogTextbookIn,
    offering: CourseOffering | None,
    planned: set[object],
) -> tuple[int | None, bool]:
    identity = normalize_textbook_identity(
        title=item.title,
        isbn=item.isbn,
        author=item.author,
        publisher=item.publisher,
        edition=item.edition,
    )
    textbook, ambiguous = await find_matching_textbook(db, identity)
    if ambiguous:
        _conflict(
            report,
            "textbook_ambiguity",
            f"{record.term}/{record.external_id}",
            "同名教材缺少版次等消歧字段，已阻断关系",
        )
        _bump(report, "textbook_links_skipped", "skipped")
        return None, True
    elif textbook is None:
        if identity in planned:
            _bump(report, "textbooks_unchanged", "unchanged")
        else:
            planned.add(identity)
            _bump(report, "textbooks_added", "added")
        _bump(report, "textbook_links_added", "added")
        return None, False
    else:
        _report_metadata_conflicts(report, textbook, item)
        update_key = ("isbn_update", textbook.id, identity.isbn)
        will_update = bool(identity.isbn and textbook.isbn is None)
        first_planned_update = will_update and update_key not in planned
        if first_planned_update:
            planned.add(update_key)
        textbook_detail = "textbooks_updated" if first_planned_update else "textbooks_unchanged"
        _bump(
            report,
            textbook_detail,
            "updated" if first_planned_update else "unchanged",
        )
        link_exists = False
        if offering is not None:
            link_exists = (
                await db.execute(
                    select(OfferingTextbook).where(
                        OfferingTextbook.offering_id == offering.id,
                        OfferingTextbook.textbook_id == textbook.id,
                    )
                )
            ).scalar_one_or_none() is not None
        _bump(
            report,
            "textbook_links_unchanged" if link_exists else "textbook_links_added",
            "unchanged" if link_exists else "added",
        )
        return textbook.id, False


def _report_metadata_conflicts(
    report: CatalogImportReport, textbook: Textbook, item: CatalogTextbookIn
) -> None:
    for field in ("title", "author", "publisher", "edition"):
        incoming = getattr(item, field)
        current = getattr(textbook, field)
        if (
            incoming
            and current
            and normalize_optional_text(incoming) != normalize_optional_text(current)
        ):
            _warning(
                report,
                "textbook_metadata_warnings",
                "现有教材元数据与本批不同，已保留人工值",
            )


async def _resolve_teaching_unit_colleges(
    db: AsyncSession,
    payload: CatalogPayload,
    mapping: TeachingUnitMapPayload | None,
    report: CatalogImportReport,
) -> dict[tuple[str, str], int]:
    """只按来源、单位代码及名称精确应用受审查映射。"""
    record_units = {
        (payload.source, record.teaching_unit_code): record.teaching_unit_name
        for record in payload.records
        if record.teaching_unit_code and record.teaching_unit_name
    }
    if not record_units:
        return {}

    map_index = (
        {(item.source, item.source_code): item for item in mapping.items}
        if mapping is not None
        else {}
    )
    applicable = {key: map_index[key] for key in record_units.keys() & map_index.keys()}
    college_codes = {item.college_code for item in applicable.values()}
    colleges = {}
    if college_codes:
        rows = (await db.execute(select(College).where(College.code.in_(college_codes)))).scalars()
        colleges = {row.code: row for row in rows}

    resolved: dict[tuple[str, str], int] = {}
    for key, source_name in sorted(record_units.items()):
        item = applicable.get(key)
        if item is None:
            _warning(
                report,
                "teaching_units_unmapped",
                "开课单位没有显式学院映射，college_id 保持为空",
            )
            continue
        if item.source_name != source_name:
            _conflict(
                report,
                "teaching_unit_map_name",
                f"{key[0]}/{key[1]}",
                "显式映射中的开课单位名称与本批数据不一致",
            )
            continue
        college = colleges.get(item.college_code)
        if college is None:
            _conflict(
                report,
                "teaching_unit_map_college",
                f"{key[0]}/{key[1]}",
                "显式映射引用的学院代码不存在",
            )
            continue
        resolved[key] = college.id
    return resolved


async def _courses_by_code(db: AsyncSession, codes: set[str]) -> dict[str, Course]:
    if not codes:
        return {}
    rows = (await db.execute(select(Course).where(Course.course_code.in_(codes)))).scalars()
    return {row.course_code: row for row in rows}


async def _units_by_key(
    db: AsyncSession, payload: CatalogPayload
) -> dict[tuple[str, str], TeachingUnit]:
    codes = {record.teaching_unit_code for record in payload.records if record.teaching_unit_code}
    if not codes:
        return {}
    rows = (
        await db.execute(
            select(TeachingUnit).where(
                TeachingUnit.source == payload.source,
                TeachingUnit.source_code.in_(codes),
            )
        )
    ).scalars()
    return {(row.source, row.source_code): row for row in rows}


async def _covered_offerings(
    db: AsyncSession, payload: CatalogPayload
) -> dict[tuple[str, str], CourseOffering]:
    rows = (
        await db.execute(
            select(CourseOffering).where(
                CourseOffering.source == payload.source,
                CourseOffering.term.in_(payload.terms),
            )
        )
    ).scalars()
    return {(row.term, row.external_id): row for row in rows}


def _offering_changed(
    offering: CourseOffering,
    record: CatalogRecordIn,
    course: Course | None,
    units: dict[tuple[str, str], TeachingUnit],
    source: str,
) -> bool:
    unit = units.get((source, record.teaching_unit_code)) if record.teaching_unit_code else None
    return any(
        [
            course is not None and offering.course_id != course.id,
            offering.teaching_unit_id != (unit.id if unit else None),
            offering.lesson_code != record.lesson_code,
            offering.credit != record.credit,
        ]
    )


def _payload_sha256(payload: CatalogPayload) -> str:
    canonical = json.dumps(
        payload.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _bump(report: CatalogImportReport, detail: str, aggregate: str) -> None:
    report.details[detail] = report.details.get(detail, 0) + 1
    setattr(report.stats, aggregate, getattr(report.stats, aggregate) + 1)


def _conflict(report: CatalogImportReport, kind: str, key: str, message: str) -> None:
    report.conflicts.append(CatalogConflict(kind=kind, key=key, message=message))
    report.stats.conflicts += 1


def _warning(report: CatalogImportReport, detail: str, message: str) -> None:
    report.details[detail] = report.details.get(detail, 0) + 1
    if message not in report.warnings:
        report.warnings.append(message)


def _add_warning_count(report: CatalogImportReport, records: Iterable[CatalogRecordIn]) -> None:
    count = sum(len(record.warnings) for record in records)
    if count:
        report.warnings.append(f"采集器报告 {count} 条字段缺失或页面结构警告")
        report.details["collector_warnings"] = count


__all__ = [
    "ValidationError",
    "build_review_workbook",
    "convert_capture",
    "convert_capture_file",
    "dry_run_catalog",
    "file_sha256",
    "import_catalog",
    "load_catalog",
    "load_capture",
    "validate_catalog",
]
