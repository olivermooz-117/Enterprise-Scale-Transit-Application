"""Failed-login throttle, held in memory and therefore per process."""

import threading
import time

LIMIT = 10
WINDOW_SECONDS = 300

_attempts: dict[str, list[float]] = {}
_lock = threading.Lock()


def reserve(username: str) -> int:
    """Count an attempt. Returns 0 if allowed, else seconds until retry."""
    now = time.monotonic()
    with _lock:
        if len(_attempts) > 10_000:
            for name, times in list(_attempts.items()):
                if now - times[-1] >= WINDOW_SECONDS:
                    del _attempts[name]
        recent = [t for t in _attempts.get(username, []) if now - t < WINDOW_SECONDS]
        if len(recent) >= LIMIT:
            _attempts[username] = recent
            return int(WINDOW_SECONDS - (now - recent[0])) + 1
        _attempts[username] = recent + [now]
        return 0


def clear(username: str) -> None:
    with _lock:
        _attempts.pop(username, None)


def reset() -> None:
    with _lock:
        _attempts.clear()
