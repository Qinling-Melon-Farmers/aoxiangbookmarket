"""pytest 公共夹具：默认临时 SQLite，可由 CI 切换 PostgreSQL/Redis。"""

import os

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import dispose_session_factories, get_session_factory
from app.main import create_app
from app.models import College, Course, User
from app.models.enums import USER_ACTIVE

BASE = "/api/v1"


@pytest_asyncio.fixture(autouse=True)
async def _reset_process_caches():
    """进程级缓存（KV 后端实例）跨测试清理，避免限流窗口串场。"""
    from app.services import kv

    redis_url = os.environ.get("TEST_REDIS_URL")
    redis_client = None
    if redis_url:
        import redis.asyncio as aioredis

        redis_client = aioredis.from_url(redis_url)
        await redis_client.flushdb()
    kv._instances.clear()
    yield
    try:
        kv._instances.clear()
        if redis_client is not None:
            await redis_client.flushdb()
            await redis_client.aclose()
    finally:
        # TEST_DATABASE_URL 在 PostgreSQL CI 中跨测试相同；每个测试却使用独立事件循环。
        # 必须在当前循环结束前关闭 asyncpg 连接池，禁止缓存连接跨循环复用。
        await dispose_session_factories()


def make_settings(tmp_path) -> Settings:
    database_url = os.environ.get(
        "TEST_DATABASE_URL",
        f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
    )
    return Settings(
        _env_file=None,
        app_env="dev",
        secret_key="test-secret-0123456789abcdef-0123456789abcdef",
        database_url=database_url,
        redis_url=os.environ.get("TEST_REDIS_URL") or None,
        upload_dir=str(tmp_path / "uploads"),
        private_upload_dir=str(tmp_path / "private_uploads"),
        verification_encryption_key="test-verification-encryption-key",
    )


@pytest_asyncio.fixture
async def settings(tmp_path):
    return make_settings(tmp_path)


@pytest_asyncio.fixture
async def db(settings):
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def app(settings, tmp_path):
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()

    application = create_app(settings)

    factory = get_session_factory(settings.database_url)
    async with factory() as db:
        db.add_all(
            [
                College(code="JSJ", name="计算机学院"),
                College(code="DZXX", name="电子信息学院"),
            ]
        )
        db.add(
            Course(
                course_code="MATH0001",
                name="高等数学A（上）",
            )
        )
        await db.commit()
    yield application


@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


async def create_verified_user(
    client: AsyncClient, *, email: str, student_id: str, college_id: int = 1
) -> dict:
    """走完整注册→验证流程，返回含 access_token 的响应体。"""
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": student_id,
            "nickname": "测试用户",
            "grade": 2023,
            "college_id": college_id,
            "campus_email": email,
            "password": "password123",
            "verification_method": "email",
        },
    )
    assert response.status_code == 200, response.text
    registration = response.json()
    code = registration["dev_code"]
    response = await client.post(
        f"{BASE}/auth/verify-email",
        json={"campus_email": email, "code": code},
        headers={"Authorization": f"Bearer {registration['verification_token']}"},
    )
    assert response.status_code == 200, response.text
    return response.json()


async def make_admin(db, *, email: str = "admin@mail.nwpu.edu.cn", student_id: str = "9000000001"):
    """直接落库一个已认证管理员，用于管理端接口测试。"""
    db.add(
        User(
            student_id=student_id,
            nickname="管理员",
            grade=2022,
            college_id=None,
            campus_email=email,
            password_hash=hash_password("password123"),
            verification_method="email",
            role="admin",
            status=USER_ACTIVE,
        )
    )
    await db.commit()


def auth_header(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}
