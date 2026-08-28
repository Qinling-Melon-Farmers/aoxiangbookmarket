"""路由注册表：自动发现 api/ 下暴露模块级 `router` 的模块并挂载。

新增路由模块只需定义 `router = APIRouter(prefix=..., tags=[...])`，
无需手工登记；deps 等无 router 的模块自动跳过。
注意：同一前缀下的路由顺序由模块内定义顺序决定
（如 /listings/mine 必须定义在 /listings/{id} 之前）。
"""

import pkgutil

from fastapi import APIRouter

api_router = APIRouter()

for _module in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
    _mod = __import__(f"{__name__}.{_module.name}", fromlist=["router"])
    _router = getattr(_mod, "router", None)
    if isinstance(_router, APIRouter):
        api_router.include_router(_router)
