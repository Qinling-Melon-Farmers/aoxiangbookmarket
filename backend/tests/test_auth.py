"""注册-验证-登录主链路与安全约束。"""

from conftest import BASE, auth_header, create_verified_user, make_admin

from app.models.enums import USER_PENDING


async def test_register_verify_login_me(client):
    tokens = await create_verified_user(
        client, email="stu1@mail.nwpu.edu.cn", student_id="2022300001"
    )
    assert tokens["access_token"]
    assert tokens["user"]["status"] == "正常"

    me = await client.get(f"{BASE}/auth/me", headers=auth_header(tokens))
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "stu1@mail.nwpu.edu.cn"
    assert body["college"]["name"] == "计算机学院"


async def test_register_rejects_non_campus_email(client):
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300002",
            "real_name": "外校",
            "grade": 2023,
            "college_id": 1,
            "email": "someone@qq.com",
            "password": "password123",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "domain_not_allowed"


async def test_register_duplicate_conflict(client):
    payload = {
        "student_id": "2022300003",
        "real_name": "重复",
        "grade": 2023,
        "college_id": 1,
        "email": "dup@mail.nwpu.edu.cn",
        "password": "password123",
    }
    assert (await client.post(f"{BASE}/auth/register", json=payload)).status_code == 200
    payload["student_id"] = "2022300004"  # 换学号不换邮箱
    response = await client.post(f"{BASE}/auth/register", json=payload)
    assert response.status_code == 409


async def test_send_code_rate_limited(client):
    tokens = await create_verified_user(
        client, email="rate@mail.nwpu.edu.cn", student_id="2022300005"
    )
    _ = tokens
    # 注册时已发过一条验证码，60 秒窗口内再发应被限流
    response = await client.post(
        f"{BASE}/auth/send-code", json={"email": "rate@mail.nwpu.edu.cn"}
    )
    assert response.status_code == 429


async def test_verify_wrong_code_then_correct(client):
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300006",
            "real_name": "验证码",
            "grade": 2023,
            "college_id": 1,
            "email": "code@mail.nwpu.edu.cn",
            "password": "password123",
        },
    )
    dev_code = response.json()["dev_code"]

    wrong = await client.post(
        f"{BASE}/auth/verify-email", json={"email": "code@mail.nwpu.edu.cn", "code": "000000"}
    )
    assert wrong.status_code == 400
    assert wrong.json()["error"]["code"] == "invalid_code"

    correct = await client.post(
        f"{BASE}/auth/verify-email", json={"email": "code@mail.nwpu.edu.cn", "code": dev_code}
    )
    assert correct.status_code == 200
    assert "access_token" in correct.json()


async def test_login_before_verification_forbidden(client):
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300007",
            "real_name": "待验证",
            "grade": 2023,
            "college_id": 1,
            "email": "pending@mail.nwpu.edu.cn",
            "password": "password123",
        },
    )
    _ = response
    login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "pending@mail.nwpu.edu.cn", "password": "password123"},
    )
    assert login.status_code == 403
    assert login.json()["error"]["code"] == "pending_verification"


async def test_me_requires_token(client):
    assert (await client.get(f"{BASE}/auth/me")).status_code == 401


async def test_refresh_token(client):
    tokens = await create_verified_user(
        client, email="refresh@mail.nwpu.edu.cn", student_id="2022300008"
    )
    refreshed = await client.post(
        f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200
    me = await client.get(f"{BASE}/auth/me", headers=auth_header(refreshed.json()))
    assert me.status_code == 200


async def test_admin_review_flow(client, db):
    # 未验证用户
    await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300009",
            "real_name": "人工审核",
            "grade": 2023,
            "college_id": 1,
            "email": "review@mail.nwpu.edu.cn",
            "password": "password123",
        },
    )
    await make_admin(db)

    login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    assert login.status_code == 200
    admin_tokens = login.json()

    pending = await client.get(
        f"{BASE}/admin/users", params={"status": USER_PENDING}, headers=auth_header(admin_tokens)
    )
    assert pending.status_code == 200
    targets = [u for u in pending.json() if u["email"] == "review@mail.nwpu.edu.cn"]
    assert len(targets) == 1

    activated = await client.post(
        f"{BASE}/admin/users/{targets[0]['id']}/activate", headers=auth_header(admin_tokens)
    )
    assert activated.status_code == 200
    assert activated.json()["status"] == "正常"

    # 普通用户不能访问管理端
    user_tokens = await create_verified_user(
        client, email="plain@mail.nwpu.edu.cn", student_id="2022300010"
    )
    forbidden = await client.get(f"{BASE}/admin/users", headers=auth_header(user_tokens))
    assert forbidden.status_code == 403
