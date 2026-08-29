"""命令行工具。

  conda activate aoxiang && cd backend
  python -m app.cli seed-colleges
  python -m app.cli create-admin --student-id 000000000000000 --nickname 管理员 \
      --campus-email demo-admin@mail.nwpu.edu.cn [--grade 2022]
"""

import argparse
import asyncio
import getpass
import json
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.core.errors import Conflict
from app.db.session import get_session_factory
from app.models.college import College
from app.schemas.course_import import validation_errors
from app.services import auth_service, verification_service
from app.services.course_import_service import (
    build_review_workbook,
    convert_capture_file,
    dry_run_catalog,
    file_sha256,
    import_catalog,
    validate_catalog,
)
from app.services.teaching_unit_map_service import load_teaching_unit_map

SEED_DIR = Path(__file__).parent / "db" / "seed"


async def seed_colleges(settings: Settings) -> None:
    data = json.loads((SEED_DIR / "colleges.json").read_text(encoding="utf-8"))
    factory = get_session_factory(settings.database_url)
    async with factory() as db:
        created = updated = 0
        for row in data:
            existing = (
                await db.execute(select(College).where(College.code == row["code"]))
            ).scalar_one_or_none()
            if existing is None:
                db.add(College(code=row["code"], name=row["name"], campus=row.get("campus")))
                created += 1
            else:
                existing.name = row["name"]
                if "campus" in row:
                    existing.campus = row["campus"]
                updated += 1
        await db.commit()
    print(f"院系种子完成：新增 {created}，更新 {updated}（名单以官方最新本科院系为准，需定期校对）")


async def create_admin(
    settings: Settings,
    *,
    student_id: str,
    nickname: str,
    campus_email: str,
    password: str,
    grade: int,
    college_id: int | None,
) -> None:
    factory = get_session_factory(settings.database_url)
    async with factory() as db:
        await auth_service.create_admin(
            db,
            settings,
            student_id=student_id,
            nickname=nickname,
            campus_email=campus_email,
            password=password,
            college_id=college_id,
            grade=grade,
        )
        print("管理员已创建并启用")


async def run_course_import_command(
    settings: Settings,
    *,
    action: str,
    input_path: Path,
    output: Path | None,
    teaching_unit_map_path: Path | None = None,
) -> None:
    """CLI 只负责编排参数；校验、预演和导入均委托给 service。"""
    if action == "convert":
        if output is None:
            raise SystemExit("convert 必须提供输出路径")
        try:
            payload = convert_capture_file(input_path, output)
        except (OSError, ValueError, ValidationError) as exc:
            print(
                json.dumps(
                    {"valid": False, "errors": validation_errors(exc)},
                    ensure_ascii=False,
                )
            )
            raise SystemExit(2) from exc
        print(
            json.dumps(
                {"valid": True, "catalog": str(output), "records": len(payload.records)},
                ensure_ascii=False,
            )
        )
        return
    try:
        payload = validate_catalog(input_path)
    except (OSError, ValueError, ValidationError) as exc:
        print(
            json.dumps(
                {"valid": False, "errors": validation_errors(exc)},
                ensure_ascii=False,
            )
        )
        raise SystemExit(2) from exc

    if action == "validate":
        print(
            json.dumps(
                {
                    "valid": True,
                    "schema_version": payload.schema_version,
                    "terms": payload.terms,
                    "records": len(payload.records),
                },
                ensure_ascii=False,
            )
        )
        return
    if action == "workbook":
        target = output or input_path.with_suffix(".review.xlsx")
        build_review_workbook(payload, target)
        print(json.dumps({"valid": True, "workbook": str(target)}, ensure_ascii=False))
        return

    try:
        teaching_unit_map = (
            load_teaching_unit_map(teaching_unit_map_path)
            if teaching_unit_map_path is not None
            else None
        )
    except (OSError, ValueError, ValidationError) as exc:
        print(
            json.dumps(
                {"valid": False, "errors": validation_errors(exc)},
                ensure_ascii=False,
            )
        )
        raise SystemExit(2) from exc

    factory = get_session_factory(settings.database_url)
    input_digest = file_sha256(input_path)
    async with factory() as db:
        try:
            report = (
                await dry_run_catalog(
                    db,
                    payload,
                    input_sha256=input_digest,
                    teaching_unit_map=teaching_unit_map,
                )
                if action == "dry-run"
                else await import_catalog(
                    db,
                    payload,
                    input_sha256=input_digest,
                    teaching_unit_map=teaching_unit_map,
                )
            )
        except Conflict as exc:
            print(
                json.dumps(
                    {"valid": False, "error": {"code": exc.code, "message": exc.message}},
                    ensure_ascii=False,
                )
            )
            raise SystemExit(2) from exc
        except SQLAlchemyError:
            await db.rollback()
            print(
                json.dumps(
                    {
                        "valid": False,
                        "error": {
                            "code": "CATALOG_DATABASE_ERROR",
                            "message": "课程目录数据库操作失败，未提交本批数据",
                        },
                    },
                    ensure_ascii=False,
                )
            )
            raise SystemExit(2) from None
    print(report.model_dump_json(indent=2))


async def cleanup_verifications(settings: Settings) -> None:
    factory = get_session_factory(settings.database_url)
    async with factory() as db:
        result = await verification_service.cleanup_retained_materials(db, settings)
    print(result.model_dump_json())


def main() -> None:
    parser = argparse.ArgumentParser(description="翱翔书库命令行工具")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed-colleges", help="导入内置院系名单")
    sub.add_parser("cleanup-verifications", help="清理过期审核账号与私有材料")

    admin_parser = sub.add_parser("create-admin", help="创建管理员账号")
    admin_parser.add_argument("--student-id", required=True)
    admin_parser.add_argument("--nickname", required=True)
    admin_parser.add_argument("--campus-email", required=True)
    admin_parser.add_argument("--grade", type=int, default=2022)
    admin_parser.add_argument("--college-id", type=int, default=None)

    import_parser = sub.add_parser("course-import", help="校验、审查或导入教务课程目录 JSON")
    import_sub = import_parser.add_subparsers(dest="import_action", required=True)
    for action in ("validate", "dry-run", "apply"):
        action_parser = import_sub.add_parser(action)
        action_parser.add_argument("input", type=Path)
        if action in {"dry-run", "apply"}:
            action_parser.add_argument("--teaching-unit-map", type=Path)
    workbook_parser = import_sub.add_parser("workbook")
    workbook_parser.add_argument("input", type=Path)
    workbook_parser.add_argument("--output", type=Path)
    convert_parser = import_sub.add_parser("convert")
    convert_parser.add_argument("input", type=Path)
    convert_parser.add_argument("output", type=Path)

    args = parser.parse_args()
    settings = get_settings()

    if args.command == "seed-colleges":
        asyncio.run(seed_colleges(settings))
    elif args.command == "cleanup-verifications":
        asyncio.run(cleanup_verifications(settings))
    elif args.command == "create-admin":
        password = getpass.getpass("管理员密码：")
        confirmation = getpass.getpass("再次输入管理员密码：")
        if password != confirmation:
            parser.error("两次输入的管理员密码不一致")
        asyncio.run(
            create_admin(
                settings,
                student_id=args.student_id,
                nickname=args.nickname,
                campus_email=args.campus_email,
                password=password,
                grade=args.grade,
                college_id=args.college_id,
            )
        )
    elif args.command == "course-import":
        asyncio.run(
            run_course_import_command(
                settings,
                action=args.import_action,
                input_path=args.input,
                output=getattr(args, "output", None),
                teaching_unit_map_path=getattr(args, "teaching_unit_map", None),
            )
        )


if __name__ == "__main__":
    main()
