"""异步引擎与会话。按 database_url 缓存引擎，测试用临时库天然隔离。"""

from collections.abc import AsyncIterator
from typing import Any

from fastapi import Depends
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings

_factories: dict[str, async_sessionmaker[Any]] = {}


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

        _factories[database_url] = async_sessionmaker(engine, expire_on_commit=False)
    return _factories[database_url]


async def get_db(
    settings: Settings = Depends(get_settings),
) -> AsyncIterator[AsyncSession]:
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        yield session
