"""SQLite 降级与 CI PostgreSQL/Redis 实际连接契约。"""

import os

import pytest
from sqlalchemy import func, select, text

from app.db.session import dispose_session_factories, get_session_factory
from app.services.kv import RedisKV, build_kv


async def test_database_backend_contract(db, settings):
    assert db.bind.sync_engine.hide_parameters is True
    dialect = db.bind.dialect.name
    if dialect == "sqlite":
        enabled = await db.scalar(text("PRAGMA foreign_keys"))
        assert enabled == 1
        return

    assert dialect == "postgresql"
    score = await db.scalar(select(func.similarity("高等数学", "高等数学")))
    assert score == pytest.approx(1.0)


async def test_dispose_session_factories_rebuilds_cached_engine(settings):
    first_factory = get_session_factory(settings.database_url)
    first_engine = first_factory.kw["bind"]

    await dispose_session_factories()

    second_factory = get_session_factory(settings.database_url)
    assert second_factory is not first_factory
    assert second_factory.kw["bind"] is not first_engine


async def test_required_ci_services_are_not_silently_downgraded(settings):
    if os.environ.get("REQUIRE_EXTERNAL_SERVICES") != "1":
        pytest.skip("本地 SQLite/内存模式不要求外部服务")
    assert settings.database_url.startswith("postgresql+asyncpg://")
    assert settings.redis_url
    backend = build_kv(settings.redis_url)
    assert isinstance(backend, RedisKV)
    assert await backend.incr("ci-contract", 30) == 1
    assert await backend.incr("ci-contract", 30) == 2
