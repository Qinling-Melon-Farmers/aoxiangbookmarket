"""pytest 公共夹具：独立 SQLite 测试库 + 内存限流 + 开发态验证码回显。"""

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_session_factory
from app.main import create_app
from app.models import College, Course, User
from app.models.enums import USER_ACTIVE

BASE = "/api/v1"


@pytest_asyncio.fixture(autouse=True)
async def _reset_process_caches():
    """进程级缓存（KV 后端实例）跨测试清理，避免限流窗口串场。"""
    from app.services import kv

    kv._instances.clear()
    yield
    kv._instances.clear()


def make_settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="dev",
        secret_key="test-secret-0123456789abcdef-0123456789abcdef",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        upload_dir=str(tmp_path / "uploads"),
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
                term="2025-2026-1",
                college_id=1,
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
            "real_name": "测试用户",
            "grade": 2023,
            "college_id": college_id,
            "email": email,
            "password": "password123",
        },
    )
    assert response.status_code == 200, response.text
    code = response.json()["dev_code"]
    response = await client.post(f"{BASE}/auth/verify-email", json={"email": email, "code": code})
    assert response.status_code == 200, response.text
    return response.json()


async def make_admin(db, *, email: str = "admin@mail.nwpu.edu.cn", student_id: str = "9000000001"):
    """直接落库一个已认证管理员，用于管理端接口测试。"""
    db.add(
        User(
            student_id=student_id,
            real_name="管理员",
            grade=2022,
            college_id=None,
            email=email,
            password_hash=hash_password("password123"),
            role="admin",
            status=USER_ACTIVE,
        )
    )
    await db.commit()


def auth_header(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}
