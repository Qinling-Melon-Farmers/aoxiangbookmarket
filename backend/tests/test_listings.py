"""出售信息发布 / 搜索 / 权限 / 图片上传。"""

from io import BytesIO
from pathlib import Path

import pytest
from conftest import BASE, auth_header, create_verified_user, make_admin
from fastapi import UploadFile
from PIL import Image
from sqlalchemy import func, select

from app.core.errors import PermissionDenied
from app.db.session import get_session_factory
from app.models.course import CourseOffering, OfferingTextbook
from app.models.listing import Listing, ListingImage
from app.models.user import User
from app.schemas.listing import ListingUpdateIn
from app.services import listing_service


@pytest.fixture
def listing_payload():
    return {
        "price_fen": 1500,
        "condition": "九成新",
        "delivery": "买家自取",
        "handoff_location": "长安校区-翱翔广场",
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


def valid_png(*, icc_profile: bytes | None = None) -> bytes:
    output = BytesIO()
    Image.new("RGB", (2, 2), color="white").save(
        output,
        format="PNG",
        icc_profile=icc_profile,
    )
    return output.getvalue()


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
    offering = CourseOffering(
        course_id=1,
        source="test",
        external_id="lesson-1",
        lesson_code="MATH0001.01",
        term="2025-2026-2",
        active=True,
    )
    db.add(offering)
    await db.flush()
    db.add(
        OfferingTextbook(
            offering_id=offering.id,
            textbook_id=textbook_id,
            source="test",
        )
    )
    await db.commit()

    courses = await client.get(f"{BASE}/courses", params={"q": "MATH"})
    assert courses.status_code == 200
    course_items = courses.json()["items"]
    assert len(course_items) == 1
    assert course_items[0]["textbooks"][0]["id"] == textbook_id
    assert course_items[0]["available_terms"] == ["2025-2026-2"]
    assert created.json()["catalog_relation"] is False

    by_name = await client.get(f"{BASE}/courses", params={"q": "数学"})
    assert by_name.json()["total"] == 1

    filtered = await client.get(f"{BASE}/listings", params={"course_id": course_items[0]["id"]})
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
    authed = await client.get(f"{BASE}/listings/{listing_id}", headers=auth_header(buyer))
    assert authed.json()["seller"]["contact"] is None
    assert authed.json()["contact_visible"] is False

    await client.post(
        f"{BASE}/messages",
        json={"listing_id": listing_id, "content": "请问还在吗"},
        headers=auth_header(buyer),
    )
    unlocked = await client.get(f"{BASE}/listings/{listing_id}", headers=auth_header(buyer))
    assert unlocked.json()["seller"]["contact"] == "wx-seller-001"
    assert unlocked.json()["contact_visible"] is True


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
            "nickname": "未验证",
            "grade": 2023,
            "college_id": 1,
            "campus_email": "nv@mail.nwpu.edu.cn",
            "password": "password123",
            "verification_method": "email",
        },
    )
    _ = response
    publish = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header({"access_token": "anonymous"})
    )
    assert publish.status_code == 401


async def test_upload_listing_image(client, listing_payload):
    seller = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    listing_id = created.json()["id"]

    uploaded = await client.post(
        f"{BASE}/listings/{listing_id}/images",
        files={
            "file": (
                "book.png",
                valid_png(icc_profile=b"private-listing-profile-marker"),
                "image/png",
            )
        },
        headers=auth_header(seller),
    )
    assert uploaded.status_code == 200, uploaded.text
    path = uploaded.json()["path"]
    assert path.startswith(f"/uploads/listings/{listing_id}/")
    served = await client.get(path)
    assert served.status_code == 200
    with Image.open(BytesIO(served.content)) as decoded:
        assert "icc_profile" not in decoded.info


async def test_ninth_listing_image_succeeds_tenth_is_rejected_with_stable_sort(
    client,
    db,
    settings,
    listing_payload,
):
    assert settings.listing_image_max_files == 9
    seller = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings",
        json=listing_payload,
        headers=auth_header(seller),
    )
    listing_id = created.json()["id"]

    uploaded = []
    for index in range(10):
        uploaded.append(
            await client.post(
                f"{BASE}/listings/{listing_id}/images",
                files={"file": (f"book-{index}.png", valid_png(), "image/png")},
                headers=auth_header(seller),
            )
        )
    assert [response.status_code for response in uploaded[:9]] == [200] * 9
    assert [response.json()["sort"] for response in uploaded[:9]] == list(range(9))
    assert uploaded[9].status_code == 409
    assert uploaded[9].json()["error"]["code"] == "conflict"

    db.expire_all()
    rows = list(
        (
            await db.execute(
                select(ListingImage)
                .where(ListingImage.listing_id == listing_id)
                .order_by(ListingImage.sort, ListingImage.id)
            )
        ).scalars()
    )
    assert [row.sort for row in rows] == list(range(9))
    assert len({row.path for row in rows}) == 9


async def test_listing_image_commit_failure_removes_orphan_file(
    client,
    db,
    settings,
    listing_payload,
    monkeypatch,
):
    seller_tokens = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings",
        json=listing_payload,
        headers=auth_header(seller_tokens),
    )
    listing_id = created.json()["id"]
    listing = await db.get(Listing, listing_id)
    seller = await db.get(User, listing.seller_id)

    async def fail_commit() -> None:
        raise RuntimeError("forced commit failure")

    monkeypatch.setattr(db, "commit", fail_commit)
    upload = UploadFile(filename="orphan.png", file=BytesIO(valid_png()))
    with pytest.raises(RuntimeError, match="forced commit failure"):
        await listing_service.add_listing_image(db, seller, listing, upload, settings)

    image_dir = Path(settings.upload_dir).resolve() / "listings" / str(listing_id)
    assert image_dir.exists()
    assert list(image_dir.iterdir()) == []
    assert (
        int(
            await db.scalar(
                select(func.count(ListingImage.id)).where(ListingImage.listing_id == listing_id)
            )
        )
        == 0
    )


async def test_seller_cannot_overwrite_concurrent_admin_takedown(
    client,
    db,
    settings,
    listing_payload,
):
    seller_tokens = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings",
        json=listing_payload,
        headers=auth_header(seller_tokens),
    )
    listing_id = created.json()["id"]
    stale_listing = await db.get(Listing, listing_id)
    seller = await db.scalar(select(User).where(User.id == stale_listing.seller_id))
    await db.commit()

    factory = get_session_factory(settings.database_url)
    async with factory() as other:
        current = await other.get(Listing, listing_id)
        current.status = "已下架"
        await other.commit()

    with pytest.raises(PermissionDenied):
        await listing_service.update_listing(
            db,
            seller,
            stale_listing,
            ListingUpdateIn(status="已售"),
        )
    assert stale_listing.status == "已下架"


async def test_listing_filters_and_private_status_visibility(client, listing_payload, db):
    seller = await create_seller(client)
    buyer = await create_buyer(client)
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    listing_id = created.json()["id"]
    await client.post(
        f"{BASE}/messages",
        json={"listing_id": listing_id, "content": "参与会话"},
        headers=auth_header(buyer),
    )

    filters = await client.get(
        f"{BASE}/listings",
        params={"grade": 2023, "min_price_fen": 1400, "max_price_fen": 1600},
    )
    assert filters.json()["total"] == 1
    assert (await client.get(f"{BASE}/listings", params={"grade": 2022})).json()["total"] == 0

    await client.patch(
        f"{BASE}/listings/{listing_id}",
        json={"status": "已售"},
        headers=auth_header(seller),
    )
    assert (await client.get(f"{BASE}/listings/{listing_id}")).status_code == 404
    participant = await client.get(f"{BASE}/listings/{listing_id}", headers=auth_header(buyer))
    assert participant.status_code == 200

    seller_down = await client.patch(
        f"{BASE}/listings/{listing_id}",
        json={"status": "已下架"},
        headers=auth_header(seller),
    )
    assert seller_down.status_code == 422
    await make_admin(db)
    admin_login = await client.post(
        f"{BASE}/auth/login",
        json={"account": "admin@mail.nwpu.edu.cn", "password": "password123"},
    )
    down = await client.patch(
        f"{BASE}/admin/listings/{listing_id}/status",
        json={"status": "已下架"},
        headers=auth_header(admin_login.json()),
    )
    assert down.status_code == 200
    assert (
        await client.get(f"{BASE}/listings/{listing_id}", headers=auth_header(buyer))
    ).status_code == 404
    assert (
        await client.get(f"{BASE}/listings/{listing_id}", headers=auth_header(seller))
    ).status_code == 200


async def test_rejects_fake_and_oversized_listing_images(client, listing_payload, settings):
    seller = await create_seller(client)
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    listing_id = created.json()["id"]
    fake = await client.post(
        f"{BASE}/listings/{listing_id}/images",
        files={"file": ("fake.png", b"not-an-image", "image/png")},
        headers=auth_header(seller),
    )
    assert fake.status_code == 422
    assert fake.json()["error"]["code"]

    settings.listing_image_max_file_bytes = 8
    oversized = await client.post(
        f"{BASE}/listings/{listing_id}/images",
        files={"file": ("large.png", b"012345678", "image/png")},
        headers=auth_header(seller),
    )
    assert oversized.status_code == 422
