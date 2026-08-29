"""维护 CLI 的数据同步契约。"""

import json

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from app import cli
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_session_factory
from app.models.college import College


@pytest.mark.asyncio
async def test_seed_colleges_preserves_campus_when_seed_omits_field(tmp_path, monkeypatch):
    database_url = f"sqlite+aiosqlite:///{(tmp_path / 'seed.db').as_posix()}"
    engine = create_async_engine(database_url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()

    factory = get_session_factory(database_url)
    async with factory() as session:
        session.add(College(code="TEST", name="旧学院名", campus="长安校区"))
        await session.commit()

    seed_dir = tmp_path / "seed"
    seed_dir.mkdir()
    (seed_dir / "colleges.json").write_text(
        json.dumps([{"code": "TEST", "name": "新学院名"}], ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(cli, "SEED_DIR", seed_dir)
    settings = Settings(_env_file=None, database_url=database_url)

    await cli.seed_colleges(settings)

    async with factory() as session:
        college = await session.scalar(select(College).where(College.code == "TEST"))
    assert college.name == "新学院名"
    assert college.campus == "长安校区"
