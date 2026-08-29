"""站内留言：发送、会话列表、未读数、已读回执。"""

import pytest
from conftest import BASE, auth_header, create_verified_user


@pytest.fixture
def listing_payload():
    return {
        "price_fen": 2000,
        "condition": "全新",
        "delivery": "买家自取",
        "handoff_location": "长安校区-图书馆北门",
        "textbook": {"title": "数据结构（C语言版）严蔚敏"},
    }


async def setup_listing(client, listing_payload):
    seller = await create_verified_user(
        client, email="msg-seller@mail.nwpu.edu.cn", student_id="2022300201"
    )
    created = await client.post(
        f"{BASE}/listings", json=listing_payload, headers=auth_header(seller)
    )
    assert created.status_code == 200
    buyer = await create_verified_user(
        client, email="msg-buyer@mail.nwpu.edu.cn", student_id="2022300202"
    )
    return seller, buyer, created.json()["id"]


async def test_conversation_flow(client, listing_payload):
    seller, buyer, listing_id = await setup_listing(client, listing_payload)
    buyer_id = buyer["user"]["id"]
    seller_id = seller["user"]["id"]

    # 买家咨询
    sent = await client.post(
        f"{BASE}/messages",
        json={"listing_id": listing_id, "content": "同学你好，书还在吗？"},
        headers=auth_header(buyer),
    )
    assert sent.status_code == 200, sent.text

    # 卖家会话列表：未读 1，对方是买家
    conversations = await client.get(f"{BASE}/messages/conversations", headers=auth_header(seller))
    assert conversations.status_code == 200
    items = conversations.json()["items"]
    assert len(items) == 1
    assert items[0]["unread"] == 1
    assert items[0]["peer"]["id"] == buyer_id
    assert items[0]["listing_title"] == "数据结构（C语言版）严蔚敏"

    # 卖家回复（必须指定买家）
    reply = await client.post(
        f"{BASE}/messages",
        json={"listing_id": listing_id, "content": "在的，晚上自提可以", "to_user_id": buyer_id},
        headers=auth_header(seller),
    )
    assert reply.status_code == 200

    # 买家查看会话 → 卖家的回复被标记已读
    thread = await client.get(
        f"{BASE}/messages/thread",
        params={"listing_id": listing_id, "peer_id": seller_id},
        headers=auth_header(buyer),
    )
    assert thread.status_code == 200
    assert thread.json()["total"] == 2
    assert len(thread.json()["items"]) == 2

    unread = await client.get(f"{BASE}/messages/unread-count", headers=auth_header(buyer))
    assert unread.status_code == 200
    assert unread.json()["unread"] == 0

    conversations_after = await client.get(
        f"{BASE}/messages/conversations", headers=auth_header(buyer)
    )
    assert conversations_after.json()["items"][0]["unread"] == 0


async def test_seller_cannot_message_without_target(client, listing_payload):
    seller, _buyer, listing_id = await setup_listing(client, listing_payload)
    response = await client.post(
        f"{BASE}/messages",
        json={"listing_id": listing_id, "content": "自言自语"},
        headers=auth_header(seller),
    )
    assert response.status_code == 422


async def test_stranger_cannot_read_thread(client, listing_payload):
    seller, _buyer, listing_id = await setup_listing(client, listing_payload)
    stranger = await create_verified_user(
        client, email="msg-stranger@mail.nwpu.edu.cn", student_id="2022300203"
    )
    response = await client.get(
        f"{BASE}/messages/thread",
        params={"listing_id": listing_id, "peer_id": seller["user"]["id"]},
        headers=auth_header(stranger),
    )
    assert response.status_code == 403
