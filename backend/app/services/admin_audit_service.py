"""管理员审计写入与查询服务。"""

import re
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_audit import AdminAudit
from app.schemas.admin import AdminAuditOut
from app.schemas.common import Page

_STUDENT_ID_PATTERN = re.compile(r"(?<!\d)\d{6,15}(?!\d)")
_WINDOWS_PATH_PATTERN = re.compile(r"(?i)\b[a-z]:\\[^\r\n,;，；]+")
_UNIX_PATH_PATTERN = re.compile(r"(?<!\w)/(?:[^/\s]+/)+[^\s,;，；]+")
_STORAGE_KEY_PATTERN = re.compile(r"(?i)\b[a-f0-9]{32,}\.bin\b")


def sanitize_reason(reason: str | None) -> str | None:
    """压缩审计理由并遮蔽可能误填的学号、私有路径和存储标识。"""
    if reason is None:
        return None
    value = " ".join(unicodedata.normalize("NFKC", reason).split())
    if not value:
        return None
    value = _WINDOWS_PATH_PATTERN.sub("[已脱敏路径]", value)
    value = _UNIX_PATH_PATTERN.sub("[已脱敏路径]", value)
    value = _STORAGE_KEY_PATTERN.sub("[已脱敏存储标识]", value)
    value = _STUDENT_ID_PATTERN.sub("[已脱敏账号标识]", value)
    return value[:1000]


def add_entry(
    db: AsyncSession,
    *,
    actor_user_id: int,
    action: str,
    target_type: str,
    target_id: int,
    reason: str | None = None,
) -> AdminAudit:
    """加入当前事务；由执行治理动作的 service 一并提交或回滚。"""
    entry = AdminAudit(
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        reason=sanitize_reason(reason),
    )
    db.add(entry)
    return entry


async def list_entries(
    db: AsyncSession,
    *,
    action: str | None,
    target_type: str | None,
    limit: int,
    offset: int,
) -> Page[AdminAuditOut]:
    conditions = []
    if action is not None:
        conditions.append(AdminAudit.action == action)
    if target_type is not None:
        conditions.append(AdminAudit.target_type == target_type)
    total = int(await db.scalar(select(func.count(AdminAudit.id)).where(*conditions)) or 0)
    result = await db.execute(
        select(AdminAudit)
        .where(*conditions)
        .order_by(AdminAudit.created_at.desc(), AdminAudit.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return Page(
        items=[AdminAuditOut.model_validate(item) for item in result.scalars()],
        total=total,
        limit=limit,
        offset=offset,
    )
