"""手写 Phase 4 JSON Schema 与 Pydantic 契约的一致性测试。"""

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel, ValidationError

from app.schemas.course_import import CatalogPayload, NwpuCapturePayload

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = REPO_ROOT / "scripts" / "course-crawler" / "schema"
FIXTURE_DIR = Path(__file__).parent / "fixtures"

CASES = (
    (
        CatalogPayload,
        SCHEMA_DIR / "aoxiang-catalog-v1.schema.json",
        FIXTURE_DIR / "course_catalog_v1.json",
        "CatalogRecordIn",
    ),
    (
        NwpuCapturePayload,
        SCHEMA_DIR / "nwpu-capture-v1.schema.json",
        FIXTURE_DIR / "course_capture_v1.json",
        "NwpuCaptureRecordIn",
    ),
)

BOUND_KEYS = {
    "const",
    "format",
    "maximum",
    "maxItems",
    "maxLength",
    "minimum",
    "minItems",
    "minLength",
    "pattern",
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _validator(schema_path: Path) -> Draft202012Validator:
    schema = _read_json(schema_path)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _bounds(node: dict[str, Any]) -> dict[str, Any]:
    """提取直接约束及 Pydantic nullable anyOf 中的非空约束。"""
    result = {key: value for key, value in node.items() if key in BOUND_KEYS}
    for branch in node.get("anyOf", []):
        if branch.get("type") != "null":
            result.update({key: value for key, value in branch.items() if key in BOUND_KEYS})
    return result


def _assert_bounds_cover_pydantic(
    manual_properties: dict[str, Any], generated_properties: dict[str, Any]
) -> None:
    assert set(generated_properties) <= set(manual_properties)
    for name, generated in generated_properties.items():
        generated_bounds = _bounds(generated)
        manual_bounds = _bounds(manual_properties[name])
        assert generated_bounds.items() <= manual_bounds.items(), name


@pytest.mark.parametrize(("model", "schema_path", "fixture_path", "record_definition"), CASES)
def test_fixture_passes_json_schema_and_pydantic(
    model: type[BaseModel],
    schema_path: Path,
    fixture_path: Path,
    record_definition: str,
) -> None:
    del record_definition
    data = _read_json(fixture_path)
    _validator(schema_path).validate(data)
    model.model_validate(data)


@pytest.mark.parametrize(("model", "schema_path", "fixture_path", "record_definition"), CASES)
def test_optional_fields_are_optional_in_both_contracts(
    model: type[BaseModel],
    schema_path: Path,
    fixture_path: Path,
    record_definition: str,
) -> None:
    del record_definition
    data = _read_json(fixture_path)
    for record in data["records"]:
        for field in (
            "credit",
            "teaching_unit_code",
            "teaching_unit_name",
            "textbooks",
            "warnings",
        ):
            record.pop(field, None)
    _validator(schema_path).validate(data)
    payload = model.model_validate(data)
    assert all(record.textbooks == [] and record.warnings == [] for record in payload.records)


@pytest.mark.parametrize(("model", "schema_path", "fixture_path", "record_definition"), CASES)
def test_handwritten_required_and_bounds_cover_pydantic(
    model: type[BaseModel],
    schema_path: Path,
    fixture_path: Path,
    record_definition: str,
) -> None:
    del fixture_path
    manual = _read_json(schema_path)
    generated = model.model_json_schema()
    assert set(manual["required"]) == set(generated["required"])
    _assert_bounds_cover_pydantic(manual["properties"], generated["properties"])

    manual_record = manual["$defs"]["record"]
    generated_record = generated["$defs"][record_definition]
    assert set(manual_record["required"]) == set(generated_record["required"])
    _assert_bounds_cover_pydantic(manual_record["properties"], generated_record["properties"])

    manual_textbook = manual["$defs"]["textbook"]
    generated_textbook = generated["$defs"]["CatalogTextbookIn"]
    assert set(manual_textbook["required"]) == set(generated_textbook["required"])
    _assert_bounds_cover_pydantic(manual_textbook["properties"], generated_textbook["properties"])


@pytest.mark.parametrize(("model", "schema_path", "fixture_path", "record_definition"), CASES)
def test_overlong_record_field_fails_both_contracts(
    model: type[BaseModel],
    schema_path: Path,
    fixture_path: Path,
    record_definition: str,
) -> None:
    del record_definition
    data = deepcopy(_read_json(fixture_path))
    data["records"][0]["course_name"] = "课" * 129
    assert not _validator(schema_path).is_valid(data)
    with pytest.raises(ValidationError):
        model.model_validate(data)


@pytest.mark.parametrize(("model", "schema_path", "fixture_path", "record_definition"), CASES)
def test_timezone_is_required_by_both_contracts(
    model: type[BaseModel],
    schema_path: Path,
    fixture_path: Path,
    record_definition: str,
) -> None:
    del record_definition
    data = deepcopy(_read_json(fixture_path))
    data["exported_at"] = "2026-08-29T10:00:00"
    assert not _validator(schema_path).is_valid(data)
    with pytest.raises(ValidationError):
        model.model_validate(data)
