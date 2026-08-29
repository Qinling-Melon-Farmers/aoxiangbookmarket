"""异步引擎与会话。按 database_url 缓存引擎，并提供显式生命周期清理。"""

from collections.abc import AsyncIterator
from typing import Any

from fastapi import Depends
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings

_factories: dict[str, async_sessionmaker[Any]] = {}
_engines: dict[str, AsyncEngine] = {}


def get_session_factory(database_url: str) -> async_sessionmaker[Any]:
    if database_url not in _factories:
        engine = create_async_engine(
            database_url,
            pool_pre_ping=True,
            hide_parameters=True,
        )
        if database_url.startswith("sqlite"):

            @event.listens_for(engine.sync_engine, "connect")
            def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
                del connection_record
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        _engines[database_url] = engine
        _factories[database_url] = async_sessionmaker(engine, expire_on_commit=False)
    return _factories[database_url]


async def dispose_session_factories() -> None:
    """释放进程内缓存的异步连接池；测试循环或应用生命周期结束时调用。"""
    engines = list(_engines.values())
    # 先摘除缓存，避免 dispose 期间的新调用取得正在关闭的连接池。
    _engines.clear()
    _factories.clear()
    for engine in engines:
        await engine.dispose()


async def get_db(
    settings: Settings = Depends(get_settings),
) -> AsyncIterator[AsyncSession]:
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        yield session
