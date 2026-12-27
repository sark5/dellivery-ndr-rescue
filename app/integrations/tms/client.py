
import asyncio
from typing import Any

import httpx

from app.integrations.tms.errors import (
    TMSHTTPError,
    TMSConnectionError,
    TMSResponseError
)

from app.integrations.tms.rate_limiter import RateLimiter
from app.integrations.tms.retry import (
    RetryPolicy,
    parse_retry_after
)
import hashlib

from app.integrations.tms.rate_limiter import (
    RateLimiter,
    get_shared_rate_limiter
)
class TMSClient:

    SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        timeout: float = 15.0,
        max_retries: int = 4,
        requests_per_second: float = 0.45,
        retry_policy: RetryPolicy | None = None
    ):

        self.api_key = api_key

        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/",
            timeout=httpx.Timeout(timeout)
        )

        self.rate_limiter = RateLimiter(
            requests_per_second
        )

        self.retry_policy = (
            retry_policy
            or RetryPolicy(max_retries=max_retries)
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.close()

    async def close(self):
        await self._http.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json: dict | None = None,
        auth: bool = True,
        idempotency_key: str | None = None
    ) -> Any:

        method = method.upper()

        # A write is retryable only if the same logical
        # action has a stable idempotency key.
        retryable = (
            method in self.SAFE_METHODS
            or bool(idempotency_key)
        )

        headers = {}

        if auth:

            if not self.api_key:
                raise ValueError(
                    "TMS API key is missing"
                )

            headers["Authorization"] = (
                f"Bearer {self.api_key}"
            )

        if idempotency_key:

            headers["Idempotency-Key"] = (
                idempotency_key
            )

        for attempt in range(
            self.retry_policy.max_retries + 1
        ):

            await self.rate_limiter.acquire()

            try:

                response = await self._http.request(
                    method,
                    path,
                    params=params,
                    json=json,
                    headers=headers
                )

            except httpx.TransportError as exc:

                if (
                    not retryable
                    or attempt >= self.retry_policy.max_retries
                ):

                    raise TMSConnectionError(
                        f"TMS connection failed for {method} {path}"
                    ) from exc

                await asyncio.sleep(
                    self.retry_policy.backoff(attempt)
                )

                continue

            # Rate limiting
            if response.status_code == 429:

                delay = parse_retry_after(
                    response.headers.get("Retry-After")
                )

                if delay is None:
                    delay = 2.0

                await self.rate_limiter.defer_for(delay)

                if (
                    retryable
                    and attempt < self.retry_policy.max_retries
                ):
                    continue

                raise TMSHTTPError(
                    429, method, path
                )

            # Transient server failures
            if 500 <= response.status_code <= 599:

                if (
                    retryable
                    and attempt < self.retry_policy.max_retries
                ):

                    await asyncio.sleep(
                        self.retry_policy.backoff(attempt)
                    )

                    continue

                raise TMSHTTPError(
                    response.status_code,
                    method,
                    path
                )

            # Other unsuccessful responses
            if not response.is_success:

                raise TMSHTTPError(
                    response.status_code,
                    method,
                    path
                )

            # Empty successful response
            if response.status_code == 204 or not response.content:
                return None

            # Parse JSON
            try:

                return response.json()

            except ValueError as exc:

                raise TMSResponseError(
                    f"Invalid JSON returned for {method} {path}"
                ) from exc

        raise TMSConnectionError(
            f"Retry attempts exhausted for {method} {path}"
        )