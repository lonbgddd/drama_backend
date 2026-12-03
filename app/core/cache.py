import time
from typing import Any


class TTLCache:
    """Tiny in-process cache for hot, non-personal payloads (e.g. discover)."""

    def __init__(self):
        self._data: dict[str, tuple[float, Any]] = {}

    def get(self, key: str):
        item = self._data.get(key)
        if not item:
            return None
        expires, value = item
        if expires < time.monotonic():
            self._data.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl: float):
        if ttl > 0:
            self._data[key] = (time.monotonic() + ttl, value)

    def clear(self):
        self._data.clear()


cache = TTLCache()
