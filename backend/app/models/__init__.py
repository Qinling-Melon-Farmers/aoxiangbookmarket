"""模型注册中心。

- 自动发现：models/ 下除 enums 外的每个模块都会被 import，表自动注册进
  Base.metadata（供 Alembic autogenerate 使用），新增模型文件无需登记。
- 重导出：常用模型在此集中导出，引用方统一 `from app.models import X`。
"""

import pkgutil

from app.models.auth_code import AuthCode
from app.models.college import College
from app.models.course import Course, Textbook, TextbookAlias, course_textbooks
from app.models.listing import Listing, ListingImage
from app.models.message import Message
from app.models.user import User

_REEXPORTED = {"enums", "user", "college", "course", "listing", "message", "auth_code"}

for _module in pkgutil.iter_modules(__path__):
    if _module.name not in _REEXPORTED:
        __import__(f"{__name__}.{_module.name}")

__all__ = [
    "AuthCode",
    "College",
    "Course",
    "Textbook",
    "TextbookAlias",
    "course_textbooks",
    "Listing",
    "ListingImage",
    "Message",
    "User",
]
