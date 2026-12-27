
import random

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def parse_retry_after(value: str | None) -> float | None:

    if not value:
        return None

    try:
        return max(0.0, float(value))
    except ValueError:
        pass

    try:
        retry_time = parsedate_to_datetime(value)

        if retry_time.tzinfo is None:
            retry_time = retry_time.replace(
                tzinfo=timezone.utc
            )

        delay = (
            retry_time - datetime.now(timezone.utc)
        ).total_seconds()

        return max(0.0, delay)

    except (TypeError, ValueError, OverflowError):
        return None


@dataclass(frozen=True)
class RetryPolicy:

    max_retries: int = 4

    base_delay_seconds: float = 0.5

    max_delay_seconds: float = 8.0

    def backoff(self, retry_number: int) -> float:

        ceiling = min(
            self.max_delay_seconds,
            self.base_delay_seconds * (2 ** retry_number)
        )

        # Full jitter avoids synchronized retry bursts.
        return random.uniform(0, ceiling)
