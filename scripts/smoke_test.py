"""端到端冒烟测试：注册→邮箱验证→登录→发布→搜索→留言。

前置：后端以开发环境和 dev_echo 启动，数据库为空或可重复。
运行：conda run -n aoxiang python scripts/smoke_test.py
可用 SMOKE_BASE_URL 覆盖地址；脚本拒绝连接非开发环境。
"""

import os
import secrets
import sys

import httpx

BASE = os.environ.get("SMOKE_BASE_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")
# 每次运行使用唯一账号，脚本可重复执行
RUN = f"{secrets.randbelow(100_000_000):08d}"


def register_and_verify(client: httpx.Client, email: str, student_id: str) -> dict:
    r = client.post(
        "/auth/register",
        json={
            "student_id": student_id,
            "nickname": "冒烟测试",
            "grade": 2023,
            "college_id": 1,
            "campus_email": email,
            "password": "password123",
            "verification_method": "email",
        },
    )
    r.raise_for_status()
    registration = r.json()
    code = registration["dev_code"]
    assert code, "开发环境应回显验证码"
    r = client.post(
        "/auth/verify-email",
        json={"campus_email": email, "code": code},
        headers={"Authorization": f"Bearer {registration['verification_token']}"},
    )
    r.raise_for_status()
    return r.json()


def main() -> int:
    client = httpx.Client(base_url=BASE, timeout=15)

    health_response = client.get("/health")
    health_response.raise_for_status()
    health = health_response.json()
    if health["env"] != "dev":
        raise RuntimeError("冒烟脚本只允许连接开发环境")
    print(f"[1] health: {health['status']} env={health['env']}")

    seller = register_and_verify(client, f"smoke-s{RUN}@mail.nwpu.edu.cn", f"2022{RUN}01")
    print(f"[2] 卖家注册+验证: {seller['user']['nickname']} status={seller['user']['status']}")
    seller_h = {"Authorization": f"Bearer {seller['access_token']}"}

    r = client.post(
        "/listings",
        headers=seller_h,
        json={
            "price_fen": 1200,
            "condition": "九成新",
            "delivery": "买家自取",
            "handoff_location": "长安校区-星天苑食堂门口",
            "description": "考研复试前甩卖，无笔记",
            "textbook": {"title": "高等数学（上册）同济第八版", "publisher": "高等教育出版社"},
        },
    )
    r.raise_for_status()
    listing = r.json()
    print(f"[3] 发布出售信息: id={listing['id']} 教材={listing['textbook']['title']}")

    r = client.get("/search/textbooks", params={"q": "高等数学"})
    items = r.json()["items"]
    assert r.json()["total"] >= 1 and items[0]["on_sale_count"] >= 1
    print(f"[4] 模糊搜索'高等数学': 命中 {items[0]['title']} 在售 {items[0]['on_sale_count']} 本")

    buyer = register_and_verify(client, f"smoke-b{RUN}@mail.nwpu.edu.cn", f"2022{RUN}02")
    buyer_h = {"Authorization": f"Bearer {buyer['access_token']}"}

    detail_guest = client.get(f"/listings/{listing['id']}")
    assert detail_guest.json()["seller"]["contact"] is None, "游客不应看到联系方式"
    detail_authed = client.get(f"/listings/{listing['id']}", headers=buyer_h)
    print(f"[5] 详情浏览量={detail_authed.json()['views']}，游客联系方式已隐藏")

    r = client.post(
        "/messages",
        headers=buyer_h,
        json={"listing_id": listing["id"], "content": "同学你好，书还在吗？"},
    )
    r.raise_for_status()
    r = client.get("/messages/conversations", headers=seller_h)
    conv = r.json()["items"][0]
    print(f"[6] 买家留言→卖家会话: 未读={conv['unread']} 来自={conv['peer']['nickname']}")

    r = client.post(
        "/messages",
        headers=seller_h,
        json={
            "listing_id": listing["id"],
            "content": "在的，晚上七点食堂门口自提",
            "to_user_id": buyer["user"]["id"],
        },
    )
    r.raise_for_status()
    print("[7] 卖家回复成功")

    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
