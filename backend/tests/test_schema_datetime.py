"""API 输出时间统一为带时区 UTC。"""

from datetime import UTC, datetime, timedelta, timezone

from app.schemas.common import UserOut
from app.schemas.listing import ListingOut
from app.schemas.message import ConversationOut, MessageOut
from app.schemas.verification import (
    VerificationMaterialAdminOut,
    VerificationRequestOut,
)


def _serialized_datetime(model, field: str) -> datetime:
    value = model.model_dump(mode="json")[field]
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def test_api_datetime_fields_serialize_as_utc_with_offset():
    naive_utc = datetime(2026, 8, 29, 4, 30)
    utc_plus_eight = datetime(2026, 8, 29, 12, 30, tzinfo=timezone(timedelta(hours=8)))
    peer = {"id": 2, "nickname": "同学", "grade": 2023}

    outputs = [
        (
            MessageOut(
                id=1,
                listing_id=1,
                from_user_id=1,
                to_user_id=2,
                content="测试",
                is_read=False,
                created_at=naive_utc,
            ),
            "created_at",
        ),
        (
            ConversationOut(
                listing_id=1,
                peer=peer,
                last_message="测试",
                last_time=utc_plus_eight,
                unread=0,
            ),
            "last_time",
        ),
        (
            ListingOut(
                id=1,
                price_fen=100,
                condition="全新",
                delivery="买家自取",
                handoff_location="校内",
                status="在售",
                views=0,
                created_at=naive_utc,
                textbook={"id": 1, "title": "教材"},
                seller=peer,
            ),
            "created_at",
        ),
        (
            VerificationRequestOut(
                id=1,
                method="campus_card",
                status="待审核",
                review_reason=None,
                reviewed_at=None,
                expires_at=utc_plus_eight,
                created_at=naive_utc,
                material_count=0,
            ),
            "expires_at",
        ),
        (
            VerificationMaterialAdminOut(
                id=1,
                media_type="image/png",
                size=1,
                sha256="0" * 64,
                created_at=utc_plus_eight,
            ),
            "created_at",
        ),
        (
            UserOut(
                id=1,
                student_id="2022300001",
                nickname="同学",
                student_type="本科",
                grade=2023,
                campus_email="student@mail.nwpu.edu.cn",
                verification_method="email",
                role="student",
                status="正常",
                created_at=naive_utc,
            ),
            "created_at",
        ),
    ]

    for model, field in outputs:
        value = _serialized_datetime(model, field)
        assert value.tzinfo is not None
        assert value.utcoffset() == timedelta(0)
        assert value.hour == 4
        assert getattr(model, field).tzinfo == UTC
