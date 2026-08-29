"""六类 HTTP 限流的边界回归。"""

from io import BytesIO

import pytest
from conftest import BASE, auth_header, create_verified_user, make_admin
from PIL import Image

from app.core.errors import PermissionDenied
from app.services import auth_service
from app.services.kv import MemoryKV


def _png_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (8, 8), color="white").save(output, format="PNG")
    return output.getvalue()


def _assert_rate_limited(response) -> None:
    assert response.status_code == 429, response.text
    assert response.json()["error"]["code"] == "rate_limited"


async def _register_card(client, student_id: str):
    return await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": student_id,
            "grade": 2023,
            "college_id": 1,
            "password": "password123",
            "verification_method": "campus_card",
        },
    )


async def _register_email(client, student_id: str, campus_email: str):
    return await client.post(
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


async def test_register_ip_rate_limit_allows_n_and_rejects_n_plus_one(client, settings):
    assert settings.register_rate_limit == "5/hour"
    settings.register_rate_limit = "2/hour"

    first = await _register_card(client, "2022400101")
    second = await _register_card(client, "2022400102")
    blocked = await _register_card(client, "2022400103")

    assert [first.status_code, second.status_code] == [200, 200]
    _assert_rate_limited(blocked)


async def test_login_ip_rate_limit_allows_n_and_rejects_n_plus_one(client, db, settings):
    assert settings.login_rate_limit == "10/5minute"
    settings.login_rate_limit = "2/5minute"
    await make_admin(db)

    for _ in range(2):
        denied = await client.post(
            f"{BASE}/auth/login",
            json={"account": "missing-account", "password": "wrong-password"},
        )
        assert denied.status_code == 401
    blocked = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    _assert_rate_limited(blocked)


async def test_send_code_email_interval_and_daily_boundaries(
    client,
    db,
    settings,
    monkeypatch,
):
    assert settings.code_resend_interval_seconds == 60
    assert settings.code_daily_limit == 10

    interval_account = await _register_email(
        client,
        "2022400201",
        "rate-interval@mail.nwpu.edu.cn",
    )
    assert interval_account.status_code == 200
    interval_blocked = await client.post(
        f"{BASE}/auth/send-code",
        json={"campus_email": "rate-interval@mail.nwpu.edu.cn"},
        headers={"Authorization": f"Bearer {interval_account.json()['verification_token']}"},
    )
    _assert_rate_limited(interval_blocked)

    isolated_kv = MemoryKV()
    clock = 0.0
    monkeypatch.setattr(isolated_kv, "_now", lambda: clock)
    settings.code_daily_limit = 2
    await auth_service.issue_code(
        db,
        isolated_kv,
        settings,
        campus_email="rate-daily@mail.nwpu.edu.cn",
        ip="127.0.0.1",
    )
    clock = 61.0
    await auth_service.issue_code(
        db,
        isolated_kv,
        settings,
        campus_email="rate-daily@mail.nwpu.edu.cn",
        ip="127.0.0.1",
    )
    clock = 122.0
    with pytest.raises(PermissionDenied) as blocked:
        await auth_service.issue_code(
            db,
            isolated_kv,
            settings,
            campus_email="rate-daily@mail.nwpu.edu.cn",
            ip="127.0.0.1",
        )
    assert blocked.value.status_code == 429
    assert blocked.value.code == "rate_limited"


async def test_send_code_ip_rate_limit_allows_n_and_rejects_n_plus_one(
    client,
    settings,
    monkeypatch,
):
    assert settings.send_code_ip_rate_limit == "10/hour"
    settings.send_code_ip_rate_limit = "2/hour"

    accounts = []
    for index in range(3):
        account = await _register_email(
            client,
            f"202240021{index}",
            f"rate-ip-{index}@mail.nwpu.edu.cn",
        )
        assert account.status_code == 200, account.text
        accounts.append(account.json())

    # 本测试只验证 HTTP IP 桶；隔离邮箱 60 秒/每日桶，避免依赖不同 KV 后端的 TTL 细节。
    async def deliver_without_email_bucket(*args, **kwargs) -> str:
        del args, kwargs
        return "123456"

    monkeypatch.setattr(auth_service, "issue_code", deliver_without_email_bucket)

    responses = []
    for index, account in enumerate(accounts):
        responses.append(
            await client.post(
                f"{BASE}/auth/send-code",
                json={"campus_email": f"rate-ip-{index}@mail.nwpu.edu.cn"},
                headers={"Authorization": f"Bearer {account['verification_token']}"},
            )
        )
    assert [response.status_code for response in responses[:2]] == [200, 200]
    _assert_rate_limited(responses[2])


async def test_verification_upload_account_rate_limit_boundary(client, db, settings):
    assert settings.verification_upload_rate_limit == "3/day"
    registration = await _register_card(client, "2022400301")
    assert registration.status_code == 200
    verification_headers = {"Authorization": f"Bearer {registration.json()['verification_token']}"}
    await make_admin(db)
    admin_login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    admin_headers = auth_header(admin_login.json())

    for index in range(3):
        submitted = await client.post(
            f"{BASE}/verifications/student-card",
            files={"files": (f"card-{index}.png", _png_bytes(), "image/png")},
            headers=verification_headers,
        )
        assert submitted.status_code == 201, submitted.text
        rejected = await client.post(
            f"{BASE}/admin/verifications/{submitted.json()['id']}/decision",
            json={"decision": "拒绝", "reason": "测试重试边界"},
            headers=admin_headers,
        )
        assert rejected.status_code == 200, rejected.text

    blocked = await client.post(
        f"{BASE}/verifications/student-card",
        files={"files": ("card-blocked.png", _png_bytes(), "image/png")},
        headers=verification_headers,
    )
    _assert_rate_limited(blocked)


async def test_message_account_rate_limit_allows_n_and_rejects_n_plus_one(
    client,
    settings,
):
    assert settings.message_rate_limit == "30/minute"
    settings.message_rate_limit = "2/minute"
    seller = await create_verified_user(
        client,
        email="rate-seller@mail.nwpu.edu.cn",
        student_id="2022400401",
    )
    buyer = await create_verified_user(
        client,
        email="rate-buyer@mail.nwpu.edu.cn",
        student_id="2022400402",
    )
    listing = await client.post(
        f"{BASE}/listings",
        json={
            "price_fen": 1000,
            "condition": "九成新",
            "delivery": "买家自取",
            "handoff_location": "长安校区",
            "textbook": {"title": "限流测试教材"},
        },
        headers=auth_header(seller),
    )
    assert listing.status_code == 200, listing.text

    responses = []
    for index in range(3):
        responses.append(
            await client.post(
                f"{BASE}/messages",
                json={"listing_id": listing.json()["id"], "content": f"消息 {index}"},
                headers=auth_header(buyer),
            )
        )
    assert [response.status_code for response in responses[:2]] == [200, 200]
    _assert_rate_limited(responses[2])


async def test_search_ip_rate_limit_allows_n_and_rejects_n_plus_one(client, settings):
    assert settings.search_rate_limit == "120/minute"
    settings.search_rate_limit = "2/minute"

    first = await client.get(f"{BASE}/search/textbooks", params={"q": "高等数学"})
    second = await client.get(f"{BASE}/search/textbooks", params={"q": "大学物理"})
    blocked = await client.get(f"{BASE}/search/textbooks", params={"q": "线性代数"})
    assert [first.status_code, second.status_code] == [200, 200]
    _assert_rate_limited(blocked)
