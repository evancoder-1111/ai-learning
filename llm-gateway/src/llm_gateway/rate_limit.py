"""In-memory fixed-window-ish rate limiter.

这是学习版限流器，目标是解释“网关为什么要限流”和“限流按什么维度做”。

当前实现：
- key 由 API 层拼成 client_id:provider。
- 每个 key 保存一个时间队列。
- 每次请求先清理窗口外的时间戳，再判断窗口内数量是否超限。

生产替换建议：
- 单实例低并发可以继续用内存。
- 多进程、多实例、K8s 部署应改为 Redis、API Gateway 或服务网格限流。
"""

from __future__ import annotations

from collections import defaultdict, deque
from time import monotonic


class InMemoryRateLimiter:
    """Simple sliding-window limiter backed by process memory."""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        """Return True when the request is allowed, otherwise False."""
        now = monotonic()
        events = self._events[key]
        cutoff = now - self.window_seconds

        # 删除窗口外的旧请求，只保留当前窗口内的请求时间。
        while events and events[0] <= cutoff:
            events.popleft()

        # 当前窗口内请求数达到上限，拒绝本次请求。
        if len(events) >= self.max_requests:
            return False

        # 记录本次请求时间。
        events.append(now)
        return True
