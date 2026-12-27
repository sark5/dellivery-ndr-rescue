import asyncio
import time
import hashlib
import weakref
class RateLimiter:
    def __init__(self,requests_per_second:float=0.45):
        if requests_per_second <=0:
            raise ValueError(
               "requests_per_second must be positive"
            )
        self.interval=1.0 / requests_per_second
        self._lock=asyncio.Lock()
        self._next_allowed=0.0
        self._paused_until=0.0
    async def acquire(self):
        async with self._lock:
            now=time.monotonic()
            allowed_at = max(
                self._next_allowed,
                self._paused_until
            )

            delay = max(0.0, allowed_at - now)

            if delay:
                await asyncio.sleep(delay)

            self._next_allowed = (
                time.monotonic() + self.interval
            )
    async def defer_for(self,seconds:float):
        async with self._lock:
            self._paused_until=max(
                self._paused_until,
                time.monotonic()+max(0.0,seconds)
            )
_SHARED_LIMITERS = weakref.WeakKeyDictionary()

def get_shared_rate_limiter(
    identity: str,
    requests_per_second: float
):

    loop = asyncio.get_running_loop()

    limiters = _SHARED_LIMITERS.setdefault(
        loop,
        {}
    )

    key = hashlib.sha256(
        identity.encode("utf-8")
    ).hexdigest()

    if key not in limiters:

        limiters[key] = RateLimiter(
            requests_per_second
        )

    return limiters[key]