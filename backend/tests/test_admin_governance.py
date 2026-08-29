"""管理员治理、别名关联与封禁权限回归。"""

from conftest import BASE, auth_header, create_verified_user, make_admin
from sqlalchemy import select

from app.models.user import User


async def _login_admin(client, account: str = "admin@mail.nwpu.edu.cn") -> dict:
    response = await client.post(
        f"{BASE}/auth/login",
        json={"account": account, "password": "password123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_admin_listing_catalog_and_alias_governance(client, db):
    seller = await create_verified_user(
        client,
        email="governance-seller@mail.nwpu.edu.cn",
        student_id="2022310001",
    )
    created = await client.post(
        f"{BASE}/listings",
        headers=auth_header(seller),
        json={
            "price_fen": 2100,
            "condition": "九成新",
            "delivery": "卖家送达",
            "handoff_location": "长安校区校内",
            "course_id": 1,
            "textbook": {
                "title": "高等数学测试教材",
                "publisher": "高等教育出版社",
            },
        },
    )
    assert created.status_code == 200, created.text
    listing_id = created.json()["id"]
    textbook_id = created.json()["textbook"]["id"]

    forbidden = await client.patch(
        f"{BASE}/admin/listings/{listing_id}/status",
        headers=auth_header(seller),
        json={"status": "已下架"},
    )
    assert forbidden.status_code == 403
    forbidden_read = await client.get(
        f"{BASE}/admin/courses/1",
        headers=auth_header(seller),
    )
    assert forbidden_read.status_code == 403

    await make_admin(db)
    admin = await _login_admin(client)
    admin_headers = auth_header(admin)
    moderated = await client.patch(
        f"{BASE}/admin/listings/{listing_id}/status",
        headers=admin_headers,
        json={"status": "已下架"},
    )
    assert moderated.status_code == 200
    assert moderated.json()["status"] == "已下架"

    reopen = await client.patch(
        f"{BASE}/listings/{listing_id}",
        headers=auth_header(seller),
        json={"status": "在售"},
    )
    assert reopen.status_code == 403
    assert reopen.json()["error"]["code"] == "permission_denied"

    revised_course = await client.patch(
        f"{BASE}/admin/courses/1",
        headers=admin_headers,
        json={"name": "高等数学 A"},
    )
    assert revised_course.status_code == 200
    current_course = await client.get(f"{BASE}/admin/courses/1", headers=admin_headers)
    assert current_course.status_code == 200
    assert current_course.json()["name"] == "高等数学 A"
    alias = await client.post(
        f"{BASE}/admin/courses/1/aliases",
        headers=admin_headers,
        json={"alias": "高数"},
    )
    assert alias.status_code == 201
    course_aliases = await client.get(
        f"{BASE}/admin/courses/1/aliases",
        headers=admin_headers,
    )
    assert course_aliases.status_code == 200
    assert course_aliases.json() == {
        "items": [alias.json()],
        "total": 1,
        "limit": 20,
        "offset": 0,
    }
    too_long_course_alias = await client.post(
        f"{BASE}/admin/courses/1/aliases",
        headers=admin_headers,
        json={"alias": "课" * 129},
    )
    assert too_long_course_alias.status_code == 422
    assert too_long_course_alias.json()["error"]["code"] == "validation_error"
    assert (await client.get(f"{BASE}/courses", params={"q": "高数"})).json()["total"] == 1

    revised_textbook = await client.patch(
        f"{BASE}/admin/textbooks/{textbook_id}",
        headers=admin_headers,
        json={
            "title": "高等数学测试教材 第八版",
            "isbn": "9787040589818",
            "author": "测试作者",
            "publisher": "高等教育出版社",
            "edition": "第八版",
        },
    )
    assert revised_textbook.status_code == 200, revised_textbook.text
    partial_revision = await client.patch(
        f"{BASE}/admin/textbooks/{textbook_id}",
        headers=admin_headers,
        json={"title": "高等数学测试教材 第八版 修订"},
    )
    assert partial_revision.status_code == 200, partial_revision.text
    assert partial_revision.json() == {
        **revised_textbook.json(),
        "title": "高等数学测试教材 第八版 修订",
    }
    empty_revision = await client.patch(
        f"{BASE}/admin/textbooks/{textbook_id}",
        headers=admin_headers,
        json={},
    )
    assert empty_revision.status_code == 422
    assert empty_revision.json()["error"]["code"] == "validation_error"
    current_textbook = await client.get(
        f"{BASE}/admin/textbooks/{textbook_id}",
        headers=admin_headers,
    )
    assert current_textbook.json() == partial_revision.json()
    textbook_alias = await client.post(
        f"{BASE}/admin/textbooks/{textbook_id}/aliases",
        headers=admin_headers,
        json={"alias": "同济高数测试"},
    )
    assert textbook_alias.status_code == 201
    textbook_aliases = await client.get(
        f"{BASE}/admin/textbooks/{textbook_id}/aliases",
        headers=admin_headers,
    )
    assert textbook_aliases.status_code == 200
    assert textbook_aliases.json()["items"] == [textbook_alias.json()]
    assert textbook_aliases.json()["total"] == 1
    search = await client.get(f"{BASE}/search/textbooks", params={"q": "同济高数测试"})
    assert search.json()["items"][0]["id"] == textbook_id

    duplicate = await client.post(
        f"{BASE}/admin/textbooks/{textbook_id}/aliases",
        headers=admin_headers,
        json={"alias": "同济高数测试"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"

    deleted_course_alias = await client.delete(
        f"{BASE}/admin/courses/1/aliases/{alias.json()['id']}",
        headers=admin_headers,
    )
    assert deleted_course_alias.status_code == 204
    course_aliases_after_delete = await client.get(
        f"{BASE}/admin/courses/1/aliases",
        headers=admin_headers,
    )
    assert course_aliases_after_delete.json()["total"] == 0

    deleted_textbook_alias = await client.delete(
        f"{BASE}/admin/textbooks/{textbook_id}/aliases/{textbook_alias.json()['id']}",
        headers=admin_headers,
    )
    assert deleted_textbook_alias.status_code == 204
    textbook_aliases_after_delete = await client.get(
        f"{BASE}/admin/textbooks/{textbook_id}/aliases",
        headers=admin_headers,
    )
    assert textbook_aliases_after_delete.json()["total"] == 0


async def test_banned_admin_cannot_keep_admin_capability(client, db):
    await make_admin(db)
    await make_admin(
        db,
        email="second-admin@mail.nwpu.edu.cn",
        student_id="9000000002",
    )
    first = await _login_admin(client)
    second = await _login_admin(client, "second-admin@mail.nwpu.edu.cn")
    second_user = await db.scalar(select(User).where(User.student_id == "9000000002"))

    banned = await client.post(
        f"{BASE}/admin/users/{second_user.id}/ban", headers=auth_header(first)
    )
    assert banned.status_code == 200
    denied = await client.get(f"{BASE}/admin/users", headers=auth_header(second))
    assert denied.status_code == 401


async def test_colleges_use_shared_page_envelope(client):
    response = await client.get(f"{BASE}/colleges")
    assert response.status_code == 200
    assert response.json() == {
        "items": response.json()["items"],
        "total": 2,
        "limit": 20,
        "offset": 0,
    }
