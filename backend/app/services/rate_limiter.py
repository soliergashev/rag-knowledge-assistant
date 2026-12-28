import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Hashable

_WINDOW_SECONDS = 60


class RateLimiter:
    """Counts requests of the last minute in memory, so each backend counts its own."""

    def __init__(self) -> None:
        self._times: defaultdict[Hashable, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def seconds_to_wait(self, caller: Hashable, per_minute: int) -> int:
        """0 if the request may go on, which also counts it."""
        now = time.monotonic()
        with self._lock:
            times = self._times[caller]
            while times and times[0] <= now - _WINDOW_SECONDS:
                times.popleft()
            if len(times) >= per_minute:
                return max(1, math.ceil(times[0] + _WINDOW_SECONDS - now))
            times.append(now)
            return 0
