
import httpx
import pytest
import respx

from app.integrations.tms import (
    TMSClient,
    TMSHTTPError
)

from app.integrations.tms.retry import RetryPolicy

BASE = "https://mock-tms.test"

def make_client(api_key="test-key"):

    return TMSClient(
        base_url=BASE,
        api_key=api_key,
        timeout=2,
        max_retries=1,
        requests_per_second=1000,
        retry_policy=RetryPolicy(
            max_retries=1,
            base_delay_seconds=0,
            max_delay_seconds=0
        )
    )

@pytest.mark.asyncio
async def test_bearer_authentication():

    with respx.mock:

        route = respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            return_value=httpx.Response(
                200,
                json={"next_page": None}
            )
        )

        client = make_client()

        try:

            await client.request(
                "GET",
                "/v1/ndr"
            )

            request = route.calls[0].request

            assert (
                request.headers["Authorization"]
                == "Bearer test-key"
            )

        finally:
            await client.close()

@pytest.mark.asyncio
async def test_get_retries_after_500():

    with respx.mock:

        route = respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            side_effect=[
                httpx.Response(500),
                httpx.Response(200, json={"items": []})
            ]
        )

        client = make_client()

        try:

            result = await client.request(
                "GET",
                "/v1/ndr"
            )

            assert result == {"items": []}
            assert len(route.calls) == 2

        finally:
            await client.close()

@pytest.mark.asyncio
async def test_get_retries_after_429():

    with respx.mock:

        route = respx.get(
            f"{BASE}/v1/ndr"
        ).mock(
            side_effect=[
                httpx.Response(
                    429,
                    headers={"Retry-After": "0"}
                ),
                httpx.Response(
                    200,
                    json={"items": []}
                )
            ]
        )

        client = make_client()

        try:

            result = await client.request(
                "GET",
                "/v1/ndr"
            )

            assert result == {"items": []}
            assert len(route.calls) == 2

        finally:
            await client.close()

@pytest.mark.asyncio
async def test_post_without_key_is_not_retried():

    with respx.mock:

        route = respx.post(
            f"{BASE}/v1/sandbox/ndr"
        ).mock(
            return_value=httpx.Response(500)
        )

        client = make_client()

        try:

            with pytest.raises(TMSHTTPError):

                await client.request(
                    "POST",
                    "/v1/sandbox/ndr",
                    json={"reason_code": "CUSTOMER_REFUSED"}
                )

            assert len(route.calls) == 1

        finally:
            await client.close()

@pytest.mark.asyncio
async def test_post_retries_with_same_idempotency_key():

    with respx.mock:

        route = respx.post(
            f"{BASE}/v1/shipments/TEST001/reattempt"
        ).mock(
            side_effect=[
                httpx.Response(500),
                httpx.Response(200, json={"success": True})
            ]
        )

        client = make_client()

        try:

            result = await client.request(
                "POST",
                "/v1/shipments/TEST001/reattempt",
                json={
                    "date": "2026-12-24",
                    "slot": "morning",
                    "note": "Customer confirmed"
                },
                idempotency_key="stable-test-key-v1"
            )

            assert result == {"success": True}

            assert len(route.calls) == 2

            for call in route.calls:

                assert (
                    call.request.headers["Idempotency-Key"]
                    == "stable-test-key-v1"
                )

        finally:
            await client.close()

@pytest.mark.asyncio
async def test_missing_api_key_is_rejected():

    client = make_client(api_key="")

    try:

        with pytest.raises(ValueError):

            await client.request(
                "GET",
                "/v1/ndr"
            )

    finally:
        await client.close()