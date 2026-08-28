"""命令行工具。

  conda activate aoxiang && cd backend
  python -m app.cli seed-colleges
  python -m app.cli create-admin --student-id 2022300258 --real-name 张三 \
      --email admin@mail.nwpu.edu.cn --password xxxxx [--grade 2022] [--college-id 1]
"""

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.college import College
from app.models.enums import USER_ACTIVE
from app.models.user import User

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
                updated += 1
        await db.commit()
    print(f"院系种子完成：新增 {created}，更新 {updated}（名单以官方最新本科院系为准，需定期校对）")


async def create_admin(
    settings: Settings, *, student_id: str, real_name: str, email: str,
    password: str, grade: int, college_id: int | None,
) -> None:
    if len(password) < 8:
        raise SystemExit("密码至少 8 位")
    factory = get_session_factory(settings.database_url)
    async with factory() as db:
        user = User(
            student_id=student_id,
            real_name=real_name,
            student_type="本科",
            grade=grade,
            college_id=college_id,
            email=email.strip().lower(),
            password_hash=hash_password(password),
            role="admin",
            status=USER_ACTIVE,
        )
        db.add(user)
        await db.commit()
        print(f"管理员已创建：{email}（已认证，无需邮箱验证）")


def main() -> None:
    parser = argparse.ArgumentParser(description="翱翔书库命令行工具")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed-colleges", help="导入内置院系名单")

    admin_parser = sub.add_parser("create-admin", help="创建管理员账号")
    admin_parser.add_argument("--student-id", required=True)
    admin_parser.add_argument("--real-name", required=True)
    admin_parser.add_argument("--email", required=True)
    admin_parser.add_argument("--password", required=True)
    admin_parser.add_argument("--grade", type=int, default=2022)
    admin_parser.add_argument("--college-id", type=int, default=None)

    args = parser.parse_args()
    settings = get_settings()

    if args.command == "seed-colleges":
        asyncio.run(seed_colleges(settings))
    elif args.command == "create-admin":
        asyncio.run(
            create_admin(
                settings,
                student_id=args.student_id,
                real_name=args.real_name,
                email=args.email,
                password=args.password,
                grade=args.grade,
                college_id=args.college_id,
            )
        )


if __name__ == "__main__":
    main()
