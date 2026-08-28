"""通用注册表：子系统以唯一键注册实现，运行时按配置/环境选择。

软件工程约定（AGENTS.md §0）：凡"多实现可插拔"的点——KV 后端、验证码投递
通道、后续的爬虫数据导入器、存储后端——一律走本注册表，禁止散落 if/else。

用法：
    POOL = Registry[str, type]("pool")
    @POOL.register("memory")
    class MemoryPool: ...

约束：键唯一，重复注册立即抛错（防止无意覆盖）；get 未注册键给出可用清单。
"""

from collections import OrderedDict
from collections.abc import Callable, Iterator
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class Registry(Generic[K, V]):
    def __init__(self, name: str) -> None:
        self.name = name
        self._items: OrderedDict[K, V] = OrderedDict()

    def register(self, key: K) -> Callable[[V], V]:
        def _wrap(obj: V) -> V:
            if key in self._items:
                raise ValueError(f"{self.name} 重复注册：{key!r}")
            self._items[key] = obj
            return obj

        return _wrap

    def get(self, key: K) -> V:
        if key not in self._items:
            available = ", ".join(map(repr, self._items)) or "（空）"
            raise KeyError(f"{self.name} 未注册：{key!r}（可用：{available}）")
        return self._items[key]

    def get_or_none(self, key: K) -> V | None:
        return self._items.get(key)

    def ordered(self) -> Iterator[tuple[K, V]]:
        """按注册顺序遍历（插入序，即模块定义序）。"""
        return iter(self._items.items())

    def __contains__(self, key: K) -> bool:
        return key in self._items
