"""管理员审计、请求体总上限与私有存储配置回归。"""

import io

import pytest
from conftest import BASE, auth_header, create_verified_user, make_admin
from httpx import ASGITransport, AsyncClient
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings
from app.core.request_limits import RequestBodyLimitMiddleware
from app.main import create_app
from app.models.admin_audit import AdminAudit
from app.models.user import User


def _image_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (32, 20), color=(30, 90, 150)).save(output, format="PNG")
    return output.getvalue()


async def _login_admin(client: AsyncClient, db) -> tuple[dict, int]:
    await make_admin(db)
    response = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    assert response.status_code == 200, response.text
    tokens = response.json()
    admin_id = await db.scalar(select(User.id).where(User.role == "admin"))
    return tokens, int(admin_id)


async def test_governance_actions_are_transactionally_audited_and_queryable(client, db):
    seller = await create_verified_user(
        client,
        email="audit-seller@mail.nwpu.edu.cn",
        student_id="2022321001",
    )
    created = await client.post(
        f"{BASE}/listings",
        headers=auth_header(seller),
        json={
            "price_fen": 1800,
            "condition": "九成新",
            "delivery": "买家自取",
            "handoff_location": "长安校区",
            "course_id": 1,
            "textbook": {"title": "审计测试教材"},
        },
    )
    listing_id = created.json()["id"]
    textbook_id = created.json()["textbook"]["id"]
    admin, admin_id = await _login_admin(client, db)
    headers = auth_header(admin)

    sensitive_reason = "处置账号 2022321001，材料 C:\\private\\0123456789abcdef.bin"
    moderated = await client.patch(
        f"{BASE}/admin/listings/{listing_id}/status",
        headers=headers,
        json={"status": "已下架", "reason": sensitive_reason},
    )
    assert moderated.status_code == 200, moderated.text
    assert (
        await client.patch(
            f"{BASE}/admin/courses/1",
            headers=headers,
            json={"name": "审计课程"},
        )
    ).status_code == 200
    course_alias = await client.post(
        f"{BASE}/admin/courses/1/aliases",
        headers=headers,
        json={"alias": "审计课"},
    )
    assert course_alias.status_code == 201
    assert (
        await client.delete(
            f"{BASE}/admin/courses/1/aliases/{course_alias.json()['id']}",
            headers=headers,
        )
    ).status_code == 204
    assert (
        await client.patch(
            f"{BASE}/admin/textbooks/{textbook_id}",
            headers=headers,
            json={"title": "审计测试教材（修订）"},
        )
    ).status_code == 200
    textbook_alias = await client.post(
        f"{BASE}/admin/textbooks/{textbook_id}/aliases",
        headers=headers,
        json={"alias": "审计教材"},
    )
    assert textbook_alias.status_code == 201
    assert (
        await client.delete(
            f"{BASE}/admin/textbooks/{textbook_id}/aliases/{textbook_alias.json()['id']}",
            headers=headers,
        )
    ).status_code == 204

    response = await client.get(f"{BASE}/admin/audits", params={"limit": 20}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 7
    assert {item["action"] for item in body["items"]} == {
        "listing.status_changed",
        "course.revised",
        "course_alias.created",
        "course_alias.deleted",
        "textbook.revised",
        "textbook_alias.created",
        "textbook_alias.deleted",
    }
    assert {item["actor_user_id"] for item in body["items"]} == {admin_id}
    moderation_audit = next(
        item for item in body["items"] if item["action"] == "listing.status_changed"
    )
    assert "2022321001" not in moderation_audit["reason"]
    assert "private" not in moderation_audit["reason"].lower()
    assert moderation_audit["target_id"] == listing_id


async def test_verification_decision_audit_never_copies_sensitive_identifiers(client, db):
    registration = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022321002",
            "grade": 2023,
            "college_id": 1,
            "password": "password123",
            "verification_method": "campus_card",
        },
    )
    verification_token = registration.json()["verification_token"]
    submitted = await client.post(
        f"{BASE}/verifications/student-card",
        files={"files": ("card.png", _image_bytes(), "image/png")},
        headers={"Authorization": f"Bearer {verification_token}"},
    )
    request_id = submitted.json()["id"]
    admin, admin_id = await _login_admin(client, db)
    decision = await client.post(
        f"{BASE}/admin/verifications/{request_id}/decision",
        headers=auth_header(admin),
        json={
            "decision": "拒绝",
            "reason": "账号 2022321002 的 C:\\private\\abcdef0123456789.bin 无法辨认",
        },
    )
    assert decision.status_code == 200, decision.text

    audit = await db.scalar(select(AdminAudit).where(AdminAudit.action == "verification.rejected"))
    assert audit is not None
    assert audit.actor_user_id == admin_id
    assert audit.target_type == "verification_request"
    assert audit.target_id == request_id
    assert "2022321002" not in (audit.reason or "")
    assert "private" not in (audit.reason or "").lower()


async def test_material_view_and_user_ban_are_audited(client, db):
    registration = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022321003",
            "grade": 2023,
            "college_id": 1,
            "password": "password123",
            "verification_method": "campus_card",
        },
    )
    submitted = await client.post(
        f"{BASE}/verifications/student-card",
        files={"files": ("card.png", _image_bytes(), "image/png")},
        headers={"Authorization": f"Bearer {registration.json()['verification_token']}"},
    )
    request_id = submitted.json()["id"]

    normal = await create_verified_user(
        client,
        email="audit-normal@mail.nwpu.edu.cn",
        student_id="2022321004",
    )
    admin, admin_id = await _login_admin(client, db)
    queue = await client.get(f"{BASE}/admin/verifications", headers=auth_header(admin))
    material_id = queue.json()["items"][0]["materials"][0]["id"]

    forbidden = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material_id}",
        headers=auth_header(normal),
    )
    assert forbidden.status_code == 403
    viewed = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material_id}",
        headers=auth_header(admin),
    )
    assert viewed.status_code == 200

    normal_user = await db.scalar(select(User).where(User.student_id == "2022321004"))
    banned = await client.post(
        f"{BASE}/admin/users/{normal_user.id}/ban",
        headers=auth_header(admin),
    )
    assert banned.status_code == 200

    audits = list((await db.execute(select(AdminAudit).order_by(AdminAudit.id))).scalars())
    assert [(item.action, item.target_type, item.target_id) for item in audits] == [
        ("verification.material_viewed", "verification_material", material_id),
        ("user.banned", "user", normal_user.id),
    ]
    assert {item.actor_user_id for item in audits} == {admin_id}


@pytest.mark.parametrize(
    ("path", "field_name"),
    [
        (f"{BASE}/verifications/student-card", "files"),
        (f"{BASE}/listings/1/images", "file"),
    ],
)
async def test_multipart_entry_points_share_total_request_body_limit(
    settings, path: str, field_name: str
):
    settings.max_request_body_bytes = 256
    limited_app = create_app(settings)
    transport = ASGITransport(app=limited_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as limited_client:
        response = await limited_client.post(
            path,
            files={field_name: ("oversized.png", b"x" * 1024, "image/png")},
        )
    assert response.status_code == 413
    assert response.json() == {
        "error": {
            "code": "upload_too_large",
            "message": "请求体超过允许的最大大小",
        }
    }


async def test_streamed_body_cannot_bypass_declared_request_size():
    async def consume_body(scope, receive, send):
        del scope
        while True:
            message = await receive()
            if not message.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    messages = iter(
        [
            {"type": "http.request", "body": b"1234", "more_body": True},
            {"type": "http.request", "body": b"5678", "more_body": False},
        ]
    )
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    middleware = RequestBodyLimitMiddleware(consume_body, max_body_bytes=6)
    await middleware(
        {
            "type": "http",
            "method": "POST",
            "path": "/upload",
            "headers": [(b"content-length", b"1")],
        },
        receive,
        send,
    )
    assert sent[0]["status"] == 413


async def test_chunked_multipart_is_limited_without_content_length(settings):
    settings.max_request_body_bytes = 256
    boundary = "aoxiang-request-limit-boundary"
    body = (
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="files"; filename="card.png"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode()
        + b"x" * 1024
        + f"\r\n--{boundary}--\r\n".encode()
    )

    async def chunks():
        for offset in range(0, len(body), 64):
            yield body[offset : offset + 64]

    limited_app = create_app(settings)
    transport = ASGITransport(app=limited_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as limited_client:
        response = await limited_client.post(
            f"{BASE}/verifications/student-card",
            content=chunks(),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "upload_too_large"


def test_private_storage_cannot_be_mounted_below_public_uploads(tmp_path):
    with pytest.raises(ValidationError, match="PRIVATE_UPLOAD_DIR"):
        Settings(
            _env_file=None,
            upload_dir=str(tmp_path / "uploads"),
            private_upload_dir=str(tmp_path / "uploads" / "verification"),
        )


def test_production_verification_key_must_differ_from_jwt_key(tmp_path):
    shared_key = "shared-production-key-0123456789-ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    with pytest.raises(ValidationError, match="不得复用 SECRET_KEY"):
        Settings(
            _env_file=None,
            app_env="prod",
            secret_key=shared_key,
            database_url="postgresql+asyncpg://user:password@db/aoxiang",
            redis_url="redis://redis:6379/0",
            smtp_host="smtp.example.com",
            smtp_port=465,
            smtp_user="sender@example.com",
            smtp_pass="smtp-authorization-code",
            smtp_from="翱翔书库 <sender@example.com>",
            upload_dir=str(tmp_path / "uploads"),
            private_upload_dir=str(tmp_path / "private_uploads"),
            verification_encryption_key=shared_key,
        )


def test_production_verification_key_rejects_low_diversity(tmp_path):
    with pytest.raises(ValidationError, match="必须是至少 32 位的随机值"):
        Settings(
            _env_file=None,
            app_env="prod",
            secret_key="valid-production-secret-0123456789-ABCDEFGHIJKLMNOPQRSTUVWXYZ",
            database_url="postgresql+asyncpg://user:password@db/aoxiang",
            redis_url="redis://redis:6379/0",
            smtp_host="smtp.example.com",
            smtp_port=465,
            smtp_user="sender@example.com",
            smtp_pass="smtp-authorization-code",
            smtp_from="翱翔书库 <sender@example.com>",
            upload_dir=str(tmp_path / "uploads"),
            private_upload_dir=str(tmp_path / "private_uploads"),
            verification_encryption_key="x" * 32,
        )
