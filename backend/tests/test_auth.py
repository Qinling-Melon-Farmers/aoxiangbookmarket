"""双路径认证、受限会话与一卡通材料安全测试。"""

import asyncio
import io
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import (
    BASE,
    auth_header,
    create_verified_user,
    make_admin,
    make_settings,
)
from PIL import Image
from sqlalchemy import func, select
from starlette.requests import Request

from app.api.deps import _resolve_client_ip
from app.core.errors import Conflict, InvalidCode
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.enums import USER_ACTIVE, USER_BANNED, USER_PENDING
from app.models.user import User
from app.models.verification import VerificationMaterial, VerificationRequest
from app.services import auth_service, verification_service


def _image_bytes(image_format: str = "PNG", *, icc_profile: bytes | None = None) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (32, 20), color=(20, 80, 140)).save(
        output,
        format=image_format,
        icc_profile=icc_profile,
    )
    return output.getvalue()


async def _register_card(client, student_id: str = "2022301001") -> dict:
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": student_id,
            "grade": 2023,
            "college_id": 1,
            "password": "password123",
            "verification_method": "campus_card",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _submit_card(client, registration: dict, content: bytes | None = None):
    return await client.post(
        f"{BASE}/verifications/student-card",
        files={"files": ("student-card.png", content or _image_bytes(), "image/png")},
        headers={"Authorization": f"Bearer {registration['verification_token']}"},
    )


async def _register_email(client, student_id: str, campus_email: str) -> dict:
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": student_id,
            "grade": 2023,
            "college_id": 1,
            "campus_email": campus_email,
            "password": "password123",
            "verification_method": "email",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _admin_headers(client, db) -> dict:
    await make_admin(db)
    login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    assert login.status_code == 200, login.text
    return auth_header(login.json())


async def test_register_verify_login_me(client):
    tokens = await create_verified_user(
        client, email="STU1@MAIL.NWPU.EDU.CN", student_id="2022300001"
    )
    assert tokens["access_token"]
    assert tokens["session_scope"] == "business"
    assert tokens["user"]["status"] == "正常"
    assert tokens["user"]["campus_email"] == "stu1@mail.nwpu.edu.cn"
    assert tokens["user"]["created_at"].endswith(("Z", "+00:00"))
    assert "real_name" not in tokens["user"]

    me = await client.get(f"{BASE}/auth/me", headers=auth_header(tokens))
    assert me.status_code == 200
    assert me.json()["college"]["name"] == "计算机学院"


async def test_concurrent_registration_returns_one_generic_conflict(client, db):
    payload = {
        "student_id": "2022300030",
        "grade": 2023,
        "college_id": 1,
        "password": "password123",
        "verification_method": "campus_card",
    }
    first, second = await asyncio.gather(
        client.post(f"{BASE}/auth/register", json=payload),
        client.post(f"{BASE}/auth/register", json=payload),
    )
    assert sorted((first.status_code, second.status_code)) == [200, 409]
    conflict = first if first.status_code == 409 else second
    assert conflict.json() == {
        "error": {
            "code": "conflict",
            "message": "注册信息已存在或不可用",
        }
    }
    assert int(await db.scalar(select(func.count(User.id)))) == 1


async def test_register_generates_nickname_and_rejects_wrong_email_contract(client):
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300002",
            "grade": 2023,
            "college_id": 1,
            "campus_email": "someone@qq.com",
            "password": "password123",
            "verification_method": "email",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "domain_not_allowed"

    card = await _register_card(client, "2022300003")
    assert card["user"]["nickname"].startswith("用户")
    assert len(card["user"]["nickname"]) == 10
    assert card["user"]["campus_email"] is None


async def test_duplicate_conflict_does_not_identify_private_field(client):
    first = await _register_card(client, "2022300004")
    assert first["user"]["status"] == "待验证"
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300004",
            "grade": 2023,
            "college_id": 1,
            "password": "password123",
            "verification_method": "campus_card",
        },
    )
    assert response.status_code == 409
    second = response.json()
    assert second["error"]["code"] == "conflict"
    assert "学号" not in second["error"]["message"]


async def test_code_is_single_use_and_error_limit_is_enforced(client):
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300005",
            "nickname": "验证码",
            "grade": 2023,
            "college_id": 1,
            "campus_email": "code@mail.nwpu.edu.cn",
            "password": "password123",
            "verification_method": "email",
        },
    )
    registration = response.json()
    dev_code = registration["dev_code"]
    verification_headers = {"Authorization": f"Bearer {registration['verification_token']}"}
    for _ in range(5):
        wrong = await client.post(
            f"{BASE}/auth/verify-email",
            json={"campus_email": "code@mail.nwpu.edu.cn", "code": "999999"},
            headers=verification_headers,
        )
        assert wrong.status_code == 400
    correct = await client.post(
        f"{BASE}/auth/verify-email",
        json={"campus_email": "code@mail.nwpu.edu.cn", "code": dev_code},
        headers=verification_headers,
    )
    assert correct.status_code == 400


async def test_pending_login_only_gets_restricted_session(client):
    registration = await _register_card(client, "2022300006")
    login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "2022300006", "password": "password123"},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["session_scope"] == "verification"
    assert "access_token" not in body
    assert "refresh_token" not in body

    profile = await client.get(
        f"{BASE}/auth/me",
        headers={"Authorization": f"Bearer {registration['verification_token']}"},
    )
    assert profile.status_code == 200
    assert profile.json()["status"] == "待验证"

    updated = await client.patch(
        f"{BASE}/auth/me",
        json={"nickname": "待审核昵称", "contact": "wx_pending"},
        headers={"Authorization": f"Bearer {registration['verification_token']}"},
    )
    assert updated.status_code == 200
    assert updated.json()["nickname"] == "待审核昵称"


async def test_banned_user_access_and_refresh_tokens_stop_working(client, db):
    tokens = await create_verified_user(
        client, email="banned@mail.nwpu.edu.cn", student_id="2022300007"
    )
    user = await db.scalar(select(User).where(User.student_id == "2022300007"))
    user.status = USER_BANNED
    await db.commit()

    assert (await client.get(f"{BASE}/auth/me", headers=auth_header(tokens))).status_code == 401
    refreshed = await client.post(
        f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 401


async def test_unknown_login_still_runs_dummy_argon2(client, monkeypatch):
    calls: list[str] = []
    original = auth_service.verify_password

    def tracked_verify(plain: str, hashed: str) -> bool:
        calls.append(hashed)
        return original(plain, hashed)

    monkeypatch.setattr(auth_service, "verify_password", tracked_verify)
    response = await client.post(
        f"{BASE}/auth/login",
        json={"account": "2099999999", "password": "password123"},
    )
    assert response.status_code == 401
    assert calls == [auth_service._DUMMY_PASSWORD_HASH]


async def test_email_activation_refreshes_locked_user_status(client, db, settings):
    registration = await _register_email(
        client,
        "2022300022",
        "locked-email@mail.nwpu.edu.cn",
    )
    stale_user = await db.scalar(select(User).where(User.student_id == "2022300022"))
    assert stale_user.status == USER_PENDING
    await db.commit()

    factory = get_session_factory(settings.database_url)
    async with factory() as other:
        current = await other.get(User, stale_user.id)
        current.status = USER_BANNED
        await other.commit()

    with pytest.raises(InvalidCode):
        await auth_service.verify_email_and_activate(
            db,
            settings,
            session_user=stale_user,
            campus_email="locked-email@mail.nwpu.edu.cn",
            code=registration["dev_code"],
        )
    assert stale_user.status == USER_BANNED


async def test_expired_pending_account_is_denied_online(client, db):
    registration = await _register_card(client, "2022300023")
    user = await db.scalar(select(User).where(User.student_id == "2022300023"))
    user.created_at = verification_service._utcnow() - timedelta(days=31)
    await db.commit()

    login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "2022300023", "password": "password123"},
    )
    assert login.status_code == 410
    assert login.json()["error"]["code"] == "verification_expired"

    profile = await client.get(
        f"{BASE}/auth/me",
        headers={"Authorization": f"Bearer {registration['verification_token']}"},
    )
    assert profile.status_code == 410
    assert profile.json()["error"]["code"] == "verification_expired"


async def test_card_material_is_reencoded_encrypted_and_admin_can_approve(client, db, settings):
    registration = await _register_card(client, "2022300008")
    submitted = await _submit_card(client, registration)
    assert submitted.status_code == 201, submitted.text
    request_id = submitted.json()["id"]

    material = await db.scalar(select(VerificationMaterial))
    private_path = Path(settings.private_upload_dir) / material.storage_key
    encrypted = private_path.read_bytes()
    assert not encrypted.startswith(b"\x89PNG")
    assert b"student-card" not in material.storage_key.encode()
    public_probe = await client.get(f"/uploads/{material.storage_key}")
    assert public_probe.status_code == 404

    await make_admin(db)
    login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    admin_headers = auth_header(login.json())
    queue = await client.get(f"{BASE}/admin/verifications", headers=admin_headers)
    assert queue.status_code == 200
    item = queue.json()["items"][0]
    material_id = item["materials"][0]["id"]

    image = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material_id}",
        headers=admin_headers,
    )
    assert image.status_code == 200
    assert image.headers["cache-control"] == "no-store"
    assert image.content.startswith(b"\x89PNG")

    approved = await client.post(
        f"{BASE}/admin/verifications/{request_id}/decision",
        json={"decision": "通过"},
        headers=admin_headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "通过"
    assert approved.json()["materials"] == []
    assert not private_path.exists()
    assert await db.scalar(select(VerificationMaterial.id)) is None
    approved_user = await db.scalar(select(User).where(User.student_id == "2022300008"))
    assert approved_user.status == USER_ACTIVE

    unavailable = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material_id}",
        headers=admin_headers,
    )
    assert unavailable.status_code == 410

    login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "2022300008", "password": "password123"},
    )
    assert login.json()["session_scope"] == "business"


async def test_card_reencoding_removes_embedded_icc_metadata(client, db):
    marker = b"private-card-profile-marker"
    registration = await _register_card(client, "2022300024")
    submitted = await _submit_card(
        client,
        registration,
        _image_bytes(icc_profile=marker),
    )
    request_id = submitted.json()["id"]
    material = await db.scalar(
        select(VerificationMaterial).where(VerificationMaterial.request_id == request_id)
    )
    admin_headers = await _admin_headers(client, db)

    image = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material.id}",
        headers=admin_headers,
    )
    assert image.status_code == 200
    with Image.open(io.BytesIO(image.content)) as decoded:
        assert "icc_profile" not in decoded.info


async def test_approval_removes_materials_from_all_previous_requests(client, db, settings):
    registration = await _register_card(client, "2022300025")
    first = await _submit_card(client, registration)
    admin_headers = await _admin_headers(client, db)
    rejected = await client.post(
        f"{BASE}/admin/verifications/{first.json()['id']}/decision",
        json={"decision": "拒绝", "reason": "图片无法辨认"},
        headers=admin_headers,
    )
    assert rejected.status_code == 200
    second = await _submit_card(client, registration)
    assert second.status_code == 201

    materials = list(
        (await db.execute(select(VerificationMaterial).order_by(VerificationMaterial.id))).scalars()
    )
    paths = [Path(settings.private_upload_dir) / item.storage_key for item in materials]
    assert len(paths) == 2
    assert all(path.exists() for path in paths)

    approved = await client.post(
        f"{BASE}/admin/verifications/{second.json()['id']}/decision",
        json={"decision": "通过"},
        headers=admin_headers,
    )
    assert approved.status_code == 200, approved.text
    db.expire_all()
    assert await db.scalar(select(VerificationMaterial.id)) is None
    assert all(not path.exists() for path in paths)


async def test_card_approval_refreshes_locked_user_status(client, db, settings):
    registration = await _register_card(client, "2022300026")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    await make_admin(db)
    request = await verification_service.get_request(db, request_id)
    admin = await db.scalar(select(User).where(User.role == "admin"))
    user_id = request.user_id
    assert request.user.status == USER_PENDING
    await db.commit()

    factory = get_session_factory(settings.database_url)
    async with factory() as external_db:
        concurrent_user = await external_db.get(User, user_id)
        concurrent_user.status = USER_BANNED
        await external_db.commit()

    with pytest.raises(Conflict):
        await verification_service.decide_request(
            db,
            settings,
            request_id=request_id,
            admin=admin,
            decision="通过",
            reason=None,
        )

    db.expire_all()
    assert (await db.get(User, user_id)).status == USER_BANNED
    assert (await db.get(VerificationRequest, request_id)).status == "待审核"
    assert await db.scalar(select(VerificationMaterial.id)) is not None


async def test_invalid_image_rejected_without_database_or_file_residue(client, db, settings):
    registration = await _register_card(client, "2022300009")
    response = await _submit_card(client, registration, b"not an image")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_verification_material"
    assert await db.scalar(select(VerificationRequest.id)) is None
    private_dir = Path(settings.private_upload_dir)
    assert not private_dir.exists() or list(private_dir.iterdir()) == []


async def test_rejected_material_retention_cleanup_is_idempotent(client, db, settings):
    registration = await _register_card(client, "2022300010")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    original_material = await db.scalar(
        select(VerificationMaterial).where(VerificationMaterial.request_id == request_id)
    )
    await make_admin(db)
    admin_login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    rejected = await client.post(
        f"{BASE}/admin/verifications/{request_id}/decision",
        json={"decision": "拒绝", "reason": "图片信息无法辨认"},
        headers=auth_header(admin_login.json()),
    )
    assert rejected.status_code == 200
    reapplied = await _submit_card(client, registration)
    assert reapplied.status_code == 201

    request = await db.get(VerificationRequest, request_id)
    request.reviewed_at = verification_service._utcnow() - timedelta(days=8)
    await db.commit()
    expired_read = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{original_material.id}",
        headers=auth_header(admin_login.json()),
    )
    assert expired_read.status_code == 410
    db.expire_all()
    first = await verification_service.cleanup_retained_materials(db, settings)
    second = await verification_service.cleanup_retained_materials(db, settings)
    assert first.deleted_materials == 0
    assert second.deleted_materials == 0
    assert await db.scalar(select(VerificationMaterial.id)) is not None


async def test_pending_account_cleanup_releases_student_id(client, db, settings):
    registration = await _register_card(client, "2022300011")
    submitted = await _submit_card(client, registration)
    assert submitted.status_code == 201
    user = await db.scalar(select(User).where(User.student_id == "2022300011"))
    user.created_at = (verification_service._utcnow() - timedelta(days=31)).replace(tzinfo=None)
    await db.commit()

    cleaned = await verification_service.cleanup_retained_materials(db, settings)
    assert cleaned.deleted_users == 1
    assert await db.scalar(select(User.id).where(User.student_id == "2022300011")) is None

    registered_again = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300011",
            "grade": 2023,
            "college_id": 1,
            "password": "password123",
            "verification_method": "campus_card",
        },
    )
    assert registered_again.status_code == 200


async def test_registration_lazily_releases_expired_identity_and_materials(client, db, settings):
    registration = await _register_card(client, "2022300027")
    submitted = await _submit_card(client, registration)
    assert submitted.status_code == 201
    old_user = await db.scalar(select(User).where(User.student_id == "2022300027"))
    old_user.created_at = (verification_service._utcnow() - timedelta(days=31)).replace(tzinfo=None)
    material = await db.scalar(select(VerificationMaterial))
    material_path = Path(settings.private_upload_dir) / material.storage_key
    assert material_path.exists()
    await db.commit()

    registered_again = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300027",
            "grade": 2023,
            "college_id": 1,
            "password": "new-password123",
            "verification_method": "campus_card",
        },
    )
    assert registered_again.status_code == 200, registered_again.text

    db.expire_all()
    users = list((await db.execute(select(User).where(User.student_id == "2022300027"))).scalars())
    assert len(users) == 1
    assert users[0].status == USER_PENDING
    assert auth_service.verify_password("new-password123", users[0].password_hash)
    assert await db.scalar(select(VerificationRequest.id)) is None
    assert await db.scalar(select(VerificationMaterial.id)) is None
    assert not material_path.exists()


async def test_registration_lazily_releases_expired_email(client, db):
    old_user = User(
        student_id="2022300028",
        nickname="过期用户",
        grade=2023,
        college_id=1,
        campus_email="expired-member@mail.nwpu.edu.cn",
        password_hash=hash_password("password123"),
        verification_method="email",
        status=USER_PENDING,
        created_at=(verification_service._utcnow() - timedelta(days=31)).replace(tzinfo=None),
    )
    db.add(old_user)
    await db.commit()

    registered = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300029",
            "grade": 2023,
            "college_id": 1,
            "campus_email": "EXPIRED-MEMBER@mail.nwpu.edu.cn",
            "password": "new-password123",
            "verification_method": "email",
        },
    )
    assert registered.status_code == 200, registered.text

    db.expire_all()
    assert await db.scalar(select(User.id).where(User.student_id == "2022300028")) is None
    replacement = await db.scalar(
        select(User).where(User.campus_email == "expired-member@mail.nwpu.edu.cn")
    )
    assert replacement.student_id == "2022300029"


async def test_email_code_endpoints_require_matching_verification_session(client):
    first = await _register_email(client, "2022300012", "owner-a@mail.nwpu.edu.cn")
    second = await _register_email(client, "2022300013", "owner-b@mail.nwpu.edu.cn")
    first_headers = {"Authorization": f"Bearer {first['verification_token']}"}
    second_headers = {"Authorization": f"Bearer {second['verification_token']}"}

    no_session = await client.post(
        f"{BASE}/auth/send-code",
        json={"campus_email": "owner-a@mail.nwpu.edu.cn"},
    )
    assert no_session.status_code == 401

    mismatched_send = await client.post(
        f"{BASE}/auth/send-code",
        json={"campus_email": "owner-a@mail.nwpu.edu.cn"},
        headers=second_headers,
    )
    assert mismatched_send.status_code == 403

    mismatched_verify = await client.post(
        f"{BASE}/auth/verify-email",
        json={
            "campus_email": "owner-a@mail.nwpu.edu.cn",
            "code": first["dev_code"],
        },
        headers=second_headers,
    )
    assert mismatched_verify.status_code == 403

    from app.services import kv

    kv._instances.clear()
    own_send = await client.post(
        f"{BASE}/auth/send-code",
        json={"campus_email": "owner-a@mail.nwpu.edu.cn"},
        headers=first_headers,
    )
    assert own_send.status_code == 200


async def test_verification_token_can_only_query_approved_status(client, db):
    registration = await _register_card(client, "2022300014")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    admin_headers = await _admin_headers(client, db)
    approved = await client.post(
        f"{BASE}/admin/verifications/{request_id}/decision",
        json={"decision": "通过"},
        headers=admin_headers,
    )
    assert approved.status_code == 200

    verification_headers = {"Authorization": f"Bearer {registration['verification_token']}"}
    status_response = await client.get(f"{BASE}/verifications/me", headers=verification_headers)
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "通过"

    business_denied = await client.get(f"{BASE}/auth/me", headers=verification_headers)
    assert business_denied.status_code == 401

    user = await db.scalar(select(User).where(User.student_id == "2022300014"))
    user.status = USER_BANNED
    await db.commit()
    banned_status = await client.get(f"{BASE}/verifications/me", headers=verification_headers)
    assert banned_status.status_code == 403


async def test_verification_storage_requires_explicit_independent_key(client, db, settings):
    settings.verification_encryption_key = None
    registration = await _register_card(client, "2022300015")
    response = await _submit_card(client, registration)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "storage_unavailable"
    assert await db.scalar(select(VerificationRequest.id)) is None


async def test_material_read_without_encryption_key_returns_503(client, db, settings):
    registration = await _register_card(client, "2022300016")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    material = await db.scalar(select(VerificationMaterial))
    admin_headers = await _admin_headers(client, db)
    settings.verification_encryption_key = None

    response = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material.id}",
        headers=admin_headers,
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "storage_unavailable"


async def test_private_write_error_uses_app_error_envelope(client, db, monkeypatch):
    registration = await _register_card(client, "2022300017")

    def fail_write(path, payload):
        del path, payload
        raise OSError("synthetic write failure")

    monkeypatch.setattr(verification_service, "_write_private", fail_write)
    response = await _submit_card(client, registration)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "storage_error"
    assert await db.scalar(select(VerificationRequest.id)) is None


async def test_private_read_error_uses_app_error_envelope(client, db, monkeypatch):
    registration = await _register_card(client, "2022300018")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    material = await db.scalar(select(VerificationMaterial))
    admin_headers = await _admin_headers(client, db)

    def fail_read(path):
        del path
        raise OSError("synthetic read failure")

    monkeypatch.setattr(Path, "read_bytes", fail_read)
    response = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material.id}",
        headers=admin_headers,
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "storage_error"


async def test_approval_file_delete_failure_never_activates_user(client, db, monkeypatch):
    registration = await _register_card(client, "2022300019")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    admin_headers = await _admin_headers(client, db)

    def fail_unlink(path, missing_ok=False):
        del path, missing_ok
        raise OSError("synthetic delete failure")

    monkeypatch.setattr(Path, "unlink", fail_unlink)
    response = await client.post(
        f"{BASE}/admin/verifications/{request_id}/decision",
        json={"decision": "通过"},
        headers=admin_headers,
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "storage_error"

    user = await db.scalar(select(User).where(User.student_id == "2022300019"))
    request = await db.get(VerificationRequest, request_id)
    assert user.status == USER_PENDING
    assert request.status == "待审核"
    assert await db.scalar(select(VerificationMaterial.id)) is not None


async def test_admin_cannot_approve_request_for_banned_user(client, db):
    registration = await _register_card(client, "2022300020")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    user = await db.scalar(select(User).where(User.student_id == "2022300020"))
    user.status = USER_BANNED
    await db.commit()
    admin_headers = await _admin_headers(client, db)

    response = await client.post(
        f"{BASE}/admin/verifications/{request_id}/decision",
        json={"decision": "通过"},
        headers=admin_headers,
    )
    assert response.status_code == 409
    assert user.status == USER_BANNED
    request = await db.get(VerificationRequest, request_id)
    assert request.status == "待审核"
    assert await db.scalar(select(VerificationMaterial.id)) is not None


async def test_expired_material_read_marks_request_and_purges_file(client, db, settings):
    registration = await _register_card(client, "2022300021")
    submitted = await _submit_card(client, registration)
    request_id = submitted.json()["id"]
    request = await db.get(VerificationRequest, request_id)
    material = await db.scalar(select(VerificationMaterial))
    path = Path(settings.private_upload_dir) / material.storage_key
    request.expires_at = verification_service._utcnow() - timedelta(seconds=1)
    await db.commit()
    admin_headers = await _admin_headers(client, db)

    response = await client.get(
        f"{BASE}/admin/verifications/{request_id}/materials/{material.id}",
        headers=admin_headers,
    )
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "verification_material_unavailable"
    await db.refresh(request)
    assert request.status == "已过期"
    assert await db.scalar(select(VerificationMaterial.id)) is None
    assert not path.exists()


def test_forwarded_ip_is_only_trusted_from_configured_proxy(tmp_path):
    settings = make_settings(tmp_path)
    request = Request(
        {
            "type": "http",
            "client": ("198.51.100.10", 12345),
            "headers": [(b"x-forwarded-for", b"203.0.113.25, 198.51.100.10")],
        }
    )
    assert _resolve_client_ip(request, settings) == "198.51.100.10"

    settings.trusted_proxy_ips = "198.51.100.10"
    assert _resolve_client_ip(request, settings) == "203.0.113.25"

    spoofed = Request(
        {
            "type": "http",
            "client": ("198.51.100.10", 12345),
            "headers": [
                (b"x-forwarded-for", b"192.0.2.66, 203.0.113.25"),
            ],
        }
    )
    # 可信反代追加真实客户端地址时，攻击者伪造的最左项不能成为限流键。
    assert _resolve_client_ip(spoofed, settings) == "203.0.113.25"

    invalid_chain = Request(
        {
            "type": "http",
            "client": ("198.51.100.10", 12345),
            "headers": [(b"x-forwarded-for", b"not-an-ip, 203.0.113.25")],
        }
    )
    assert _resolve_client_ip(invalid_chain, settings) == "198.51.100.10"
