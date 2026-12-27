
import httpx
import pytest
import respx

from app.integrations.tms import TMSClient, TMSHTTPError
from app.integrations.tms.idempotency import (
    generate_idempotency_key
)
from app.integrations.tms.reconciliation import (
    write_with_reconciliation
)


BASE = "https://recovery.test"


def make_client():

    return TMSClient(
        base_url=BASE,
        api_key="test-key",
        timeout=2,
        max_retries=0,
        requests_per_second=1000
    )


def test_idempotency_key_is_stable():

    payload = {
        "date": "2026-12-28",
        "slot": "morning"
    }

    first = generate_idempotency_key(
        "AWB001", "reattempt", payload, 1
    )

    second = generate_idempotency_key(
        "AWB001",
        "reattempt",
        {"slot": "morning", "date": "2026-12-28"},
        1
    )

    assert first == second


def test_changed_payload_changes_key():

    first = generate_idempotency_key(
        "AWB001",
        "reattempt",
        {"date": "2026-12-28", "slot": "morning"},
        1
    )

    second = generate_idempotency_key(
        "AWB001",
        "reattempt",
        {"date": "2026-12-28", "slot": "evening"},
        1
    )

    assert first != second


def test_new_confirmation_changes_key():

    payload = {
        "date": "2026-12-28",
        "slot": "morning"
    }

    first = generate_idempotency_key(
        "AWB001", "reattempt", payload, 1
    )

    second = generate_idempotency_key(
        "AWB001", "reattempt", payload, 2
    )

    assert first != second


@pytest.mark.asyncio
async def test_lost_response_is_reconciled():

    state = {"reattempt": None}

    def post_handler(request):

        # Simulate: TMS successfully writes the action,
        # but its HTTP response is lost.
        import json

        state["reattempt"] = json.loads(
            request.content
        )

        raise httpx.ReadTimeout(
            "Simulated lost response"
        )

    with respx.mock:

        post_route = respx.post(
            f"{BASE}/v1/shipments/AWB001/reattempt"
        ).mock(side_effect=post_handler)

        respx.get(
            f"{BASE}/v1/shipments/AWB001"
        ).mock(
            side_effect=lambda request: httpx.Response(
                200,
                json={
                    "reattempt": state["reattempt"]
                }
            )
        )

        client = make_client()

        payload = {
            "date": "2026-12-28",
            "slot": "morning",
            "note": "Customer confirmed"
        }

        key = generate_idempotency_key(
            "AWB001",
            "reattempt",
            payload,
            1
        )

        try:

            result = await write_with_reconciliation(
                client,
                awb="AWB001",
                endpoint="/v1/shipments/AWB001/reattempt",
                payload=payload,
                idempotency_key=key,
                verify=lambda shipment, requested:
                    shipment.get("reattempt") == requested
            )

            assert result.reconciled is True

            assert result.response["reattempt"] == payload

            assert len(post_route.calls) == 1

        finally:
            await client.close()


@pytest.mark.asyncio
async def test_failed_write_is_not_reported_as_success():

    with respx.mock:

        respx.post(
            f"{BASE}/v1/shipments/AWB001/reattempt"
        ).mock(
            return_value=httpx.Response(500)
        )

        respx.get(
            f"{BASE}/v1/shipments/AWB001"
        ).mock(
            return_value=httpx.Response(
                200,
                json={"status": "pending"}
            )
        )

        client = make_client()

        try:

            with pytest.raises(TMSHTTPError):

                await write_with_reconciliation(
                    client,
                    awb="AWB001",
                    endpoint="/v1/shipments/AWB001/reattempt",
                    payload={
                        "date": "2026-12-28",
                        "slot": "morning"
                    },
                    idempotency_key="stable-key",
                    verify=lambda shipment, requested:
                        shipment.get("reattempt") == requested
                )

        finally:
            await client.close()
