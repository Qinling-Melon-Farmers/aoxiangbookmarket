"""业务枚举值。

统一用中文字符串入库（校园项目，展示零转换）；字段用 String 存储，
避免 PostgreSQL 原生 ENUM 的迁移负担。取值范围由 Pydantic schema 校验。
"""

from typing import Literal

StudentType = Literal["本科", "硕士", "博士"]
# MVP 只开放本科生注册
REGISTERED_STUDENT_TYPES: tuple[str, ...] = ("本科",)

ListingCondition = Literal["全新", "九成新", "八成新及以下"]
ListingDelivery = Literal["自取", "快递"]
ListingStatus = Literal["在售", "已预留", "已售", "已下架"]
# 卖家可自行设置的终态
SELLABLE_STATUSES: tuple[str, ...] = ("在售", "已预留", "已售", "已下架")

UserRole = Literal["student", "admin"]
UserStatus = Literal["待验证", "正常", "封禁"]

ON_SALE = "在售"
SOLD = "已售"
USER_ACTIVE = "正常"
USER_PENDING = "待验证"
USER_BANNED = "封禁"
