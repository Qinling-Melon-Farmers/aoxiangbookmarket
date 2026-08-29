"""开课单位到学生学院的显式、版本化映射加载。"""

import json
from pathlib import Path

from app.schemas.course_import import TeachingUnitMapPayload


def load_teaching_unit_map(path: Path) -> TeachingUnitMapPayload:
    """读取 UTF-8 JSON；不兼容未知版本，也不根据名称猜测。"""
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise ValueError("开课单位映射必须是 UTF-8 JSON") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"开课单位映射 JSON 格式无效：第 {exc.lineno} 行第 {exc.colno} 列"
        ) from exc
    return TeachingUnitMapPayload.model_validate(data)


__all__ = ["load_teaching_unit_map"]
