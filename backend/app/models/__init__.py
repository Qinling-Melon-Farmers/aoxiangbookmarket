"""模型注册中心。

- 自动发现：models/ 下除 enums 外的每个模块都会被 import，表自动注册进
  Base.metadata（供 Alembic autogenerate 使用），新增模型文件无需登记。
- 重导出：常用模型在此集中导出，引用方统一 `from app.models import X`。
"""

import pkgutil

from app.models.admin_audit import AdminAudit
from app.models.auth_code import AuthCode
from app.models.college import College
from app.models.course import (
    CatalogImportRun,
    Course,
    CourseAlias,
    CourseOffering,
    OfferingTextbook,
    TeachingUnit,
    Textbook,
    TextbookAlias,
)
from app.models.listing import Listing, ListingImage
from app.models.message import Message
from app.models.user import User
from app.models.verification import VerificationMaterial, VerificationRequest

_REEXPORTED = {
    "auth_code",
    "college",
    "course",
    "enums",
    "listing",
    "message",
    "user",
    "verification",
    "admin_audit",
}

for _module in pkgutil.iter_modules(__path__):
    if _module.name not in _REEXPORTED:
        __import__(f"{__name__}.{_module.name}")

__all__ = [
    "AdminAudit",
    "AuthCode",
    "College",
    "CatalogImportRun",
    "Course",
    "CourseAlias",
    "CourseOffering",
    "OfferingTextbook",
    "TeachingUnit",
    "Textbook",
    "TextbookAlias",
    "Listing",
    "ListingImage",
    "Message",
    "User",
    "VerificationMaterial",
    "VerificationRequest",
]
