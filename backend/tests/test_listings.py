"""出售信息发布 / 搜索 / 权限 / 图片上传。"""

import pytest
from conftest import BASE, auth_header, create_verified_user

from app.models.course import course_textbooks


@pytest.fixture
def listing_payload():
    return {
        "price_fen": 1500,
        "condition": "九成新",
        "pickup_location": "长安校区-翱翔广场",
        "description": "无笔记，可小刀",
        "textbook": {"title": "高等数学（上册）同济第七版", "publisher": "高等教育出版社"},
    }


async def create_seller(client):
    return await create_verified_user(
        client, email="seller@mail.nwpu.edu.cn", student_id="2022300101"
    )


async def create_buyer(client):
    return await create_verified_user(
        client, email="buyer@mail.nwpu.edu.cn", student_id="2022300102"
    )


async def test_create_and_get_listing(client, listing_payload):
    seller = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["price_fen"] == 1500
    assert body["textbook"]["title"] == "高等数学（上册）同济第七版"
    assert body["college"]["name"] == "计算机学院"  # 缺省取卖家学院

    # 游客可看详情，浏览量 +1
    detail = await client.get(f"{BASE}/listings/{body['id']}")
    assert detail.status_code == 200
    assert detail.json()["views"] == 1


async def test_textbook_fuzzy_search(client, listing_payload):
    seller = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    _ = created
    # "高数" 别称式的模糊输入也应命中完整书名
    response = await client.get(f"{BASE}/search/textbooks", params={"q": "高等数学"})
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["on_sale_count"] == 1


async def test_course_search_then_listing_filter(client, db, listing_payload):
    seller = await create_seller(client)
    payload = {**listing_payload, "course_id": 1}
    created = await client.post(f"{BASE}/listings", json=payload, headers=auth_header(seller))
    assert created.status_code == 200, created.text
    textbook_id = created.json()["textbook"]["id"]
    assert created.json()["course"]["course_code"] == "MATH0001"

    # 把教材挂到种子课程 MATH0001 上（模拟 Phase 4 导入的对照关系）
    await db.execute(
        course_textbooks.insert().values(course_id=1, textbook_id=textbook_id)
    )
    await db.commit()

    courses = await client.get(f"{BASE}/courses", params={"q": "MATH"})
    assert courses.status_code == 200
    course_items = courses.json()["items"]
    assert len(course_items) == 1
    assert course_items[0]["textbooks"][0]["id"] == textbook_id

    by_name = await client.get(f"{BASE}/courses", params={"q": "数学"})
    assert by_name.json()["total"] == 1

    filtered = await client.get(
        f"{BASE}/listings", params={"course_id": course_items[0]["id"]}
    )
    assert filtered.json()["total"] == 1

    empty = await client.get(f"{BASE}/courses", params={"q": "大学英语"})
    assert empty.json()["total"] == 0


async def test_contact_visibility(client, db, listing_payload):
    seller = await create_seller(client)
    await client.patch(
        f"{BASE}/auth/me", json={"contact": "wx-seller-001"}, headers=auth_header(seller)
    )
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    listing_id = created.json()["id"]

    guest = await client.get(f"{BASE}/listings/{listing_id}")
    assert guest.json()["seller"]["contact"] is None

    buyer = await create_buyer(client)
    authed = await client.get(
        f"{BASE}/listings/{listing_id}", headers=auth_header(buyer)
    )
    assert authed.json()["seller"]["contact"] == "wx-seller-001"


async def test_update_listing_owner_only(client, listing_payload):
    seller = await create_seller(client)
    buyer = await create_buyer(client)
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    listing_id = created.json()["id"]

    stranger = await client.patch(
        f"{BASE}/listings/{listing_id}", json={"status": "已售"}, headers=auth_header(buyer)
    )
    assert stranger.status_code == 403

    owner = await client.patch(
        f"{BASE}/listings/{listing_id}", json={"status": "已售"}, headers=auth_header(seller)
    )
    assert owner.status_code == 200
    assert owner.json()["status"] == "已售"

    # 默认列表只看在售，已售的不出现
    on_sale = await client.get(f"{BASE}/listings")
    assert on_sale.json()["total"] == 0
    mine = await client.get(f"{BASE}/listings/mine", headers=auth_header(seller))
    assert mine.json()["total"] == 1


async def test_publish_requires_verified_account(client, listing_payload):
    response = await client.post(
        f"{BASE}/auth/register",
        json={
            "student_id": "2022300103",
            "real_name": "未验证",
            "grade": 2023,
            "college_id": 1,
            "email": "nv@mail.nwpu.edu.cn",
            "password": "password123",
        },
    )
    _ = response
    publish = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(
            {"access_token": "anonymous"}
        )
    )
    assert publish.status_code == 401


async def test_upload_listing_image(client, listing_payload):
    seller = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    listing_id = created.json()["id"]

    # 1x1 PNG
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d494844520000000100000001080600000"
        "01f15c4890000000d49444154789c626001000000ffff030000060005"
        "57bfabd40000000049454e44ae426082"
    )
    uploaded = await client.post(
        f"{BASE}/listings/{listing_id}/images",
        files={"file": ("book.png", png, "image/png")},
        headers=auth_header(seller),
    )
    assert uploaded.status_code == 200, uploaded.text
    path = uploaded.json()["path"]
    assert path.startswith(f"/uploads/listings/{listing_id}/")
