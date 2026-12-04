import os
import time
from threading import Lock

from dotenv import load_dotenv

load_dotenv()

RATE_LIMIT = int(os.getenv("RATE_LIMIT_PER_MINUTE", "10"))
WINDOW = 60.0

_buckets: dict[str, list[float]] = {}
_lock = Lock()


class RateLimitError(Exception):
    def __init__(self, retry_after: float):
        self.retry_after = retry_after
        super().__init__(f"Перевищено ліміт запитів. Спробуйте через {retry_after:.0f} с.")


def settings() -> dict:
    return {
        "rate_limit_per_minute": RATE_LIMIT,
        "window_seconds": WINDOW,
    }


def acquire(client_id: str) -> None:
    now = time.time()
    
    with _lock:
        if client_id not in _buckets:
            _buckets[client_id] = []
        
        timestamps = _buckets[client_id]
        timestamps[:] = [t for t in timestamps if now - t < WINDOW]
        
        if len(timestamps) >= RATE_LIMIT:
            oldest = timestamps[0]
            retry_after = WINDOW - (now - oldest)
            raise RateLimitError(retry_after)
        
        timestamps.append(now)


def remaining(client_id: str) -> int:
    now = time.time()
    with _lock:
        timestamps = _buckets.get(client_id, [])
        active = [t for t in timestamps if now - t < WINDOW]
        return max(0, RATE_LIMIT - len(active))