"""Waiting politely when Sim Hours is busy (tutor tips, 19 Dec).

Construction picture: the supplier's line is engaged. Do not redial every second: wait 1, 2, 4, 8 ...
up to 30 s, plus a little randomness so that all students do not redial at the same moment. If the
supplier says "call back in 20 s" (the Retry-After header), wait at least that long.
"""

import asyncio
import random
import time
from email.utils import parsedate_to_datetime

MAX_WAIT = 30.0
MAX_RETRY_AFTER = 120.0   # never let one odd header stop us for longer than this


def wait_seconds(failures: int) -> float:
    """failures = 1, 2, 3 ... -> about 1, 2, 4, 8, 16, 30, 30 ... plus up to 25% randomness (30 s at most)."""
    return min(MAX_WAIT, 2.0 ** min(max(failures, 1) - 1, 10) * random.uniform(1.0, 1.25))


def retry_after_seconds(value: str | None) -> float:
    """Retry-After is either a number of seconds or a date. Anything unreadable counts as 0."""
    if not value:
        return 0.0
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = parsedate_to_datetime(value).timestamp() - time.time()
        except (TypeError, ValueError):
            return 0.0
    return min(max(seconds, 0.0), MAX_RETRY_AFTER) if seconds == seconds else 0.0


class HttpWatch:
    """The MCP library hides HTTP statuses behind a general error, so an httpx response hook notes them
    here: the last bad status, how many 401s in a row, and "do not call before" (Retry-After)."""

    def __init__(self):
        self.last_bad, self.unauthorized, self.not_before = 0, 0, 0.0
        self._refused_since = 0.0

    async def on_response(self, response) -> None:
        status = response.status_code
        if status == 401:
            if not self.unauthorized:
                self._refused_since = time.monotonic()
            self.unauthorized += 1
        elif status < 400:
            self.unauthorized = 0
        if status >= 400:
            # 405 is only the server saying "no push stream"; it is normal and not a failure.
            self.last_bad = status if status != 405 else self.last_bad
        if status in (429, 502, 503, 504):
            self.not_before = max(self.not_before,
                                  time.monotonic() + retry_after_seconds(response.headers.get("retry-after")))

    def refused(self, times: int, seconds: float) -> bool:
        """Only 401 answers, at least this many, for at least this long (a short hiccup does not count)."""
        return self.unauthorized >= times and time.monotonic() - self._refused_since >= seconds

    def hooks(self) -> dict:
        return {"response": [self.on_response]}

    async def respect_retry_after(self) -> None:
        left = self.not_before - time.monotonic()
        if left > 0:
            await asyncio.sleep(left)


_background: set = set()


def keep(coroutine) -> asyncio.Task:
    """Start background work and hold on to it: Python may drop a task that nobody refers to."""
    task = asyncio.get_running_loop().create_task(coroutine)
    _background.add(task)
    task.add_done_callback(_background.discard)
    return task


async def finish_background() -> None:
    while _background:
        await asyncio.gather(*list(_background), return_exceptions=True)
