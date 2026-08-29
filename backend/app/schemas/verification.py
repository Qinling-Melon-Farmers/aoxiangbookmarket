"""一卡通人工审核数据契约。"""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import UserOut, UTCDateTime


class VerificationMaterialAdminOut(BaseModel):
    id: int
    media_type: str
    size: int
    sha256: str
    created_at: UTCDateTime


class VerificationRequestOut(BaseModel):
    id: int
    method: Literal["campus_card"]
    status: Literal["待审核", "通过", "拒绝", "已过期"]
    review_reason: str | None
    reviewed_at: UTCDateTime | None
    expires_at: UTCDateTime
    created_at: UTCDateTime
    material_count: int


class VerificationRequestAdminOut(VerificationRequestOut):
    user: UserOut
    reviewer_id: int | None
    materials: list[VerificationMaterialAdminOut]


class VerificationDecisionIn(BaseModel):
    decision: Literal["通过", "拒绝"]
    reason: str | None = Field(default=None, max_length=500)


class CleanupResultOut(BaseModel):
    expired_requests: int
    deleted_materials: int
    deleted_users: int
