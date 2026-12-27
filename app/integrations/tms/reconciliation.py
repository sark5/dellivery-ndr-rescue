
from dataclasses import dataclass
from typing import Any, Callable

from app.integrations.tms.errors import (
    TMSHTTPError,
    TMSConnectionError
)


@dataclass(frozen=True)
class WriteResult:
    response: Any
    reconciled: bool


async def write_with_reconciliation(
    client,
    *,
    awb: str,
    endpoint: str,
    payload: dict,
    idempotency_key: str,
    verify: Callable[[dict, dict], bool]
) -> WriteResult:
    """
    Execute an idempotent TMS write.

    If the result is ambiguous, inspect shipment state
    before deciding whether the action already succeeded.

    `verify` must use the actual observed shipment schema.
    """

    try:

        response = await client.request(
            "POST",
            endpoint,
            json=payload,
            idempotency_key=idempotency_key
        )

        return WriteResult(
            response=response,
            reconciled=False
        )

    except (TMSConnectionError, TMSHTTPError) as original_error:

        # A 429 is an explicit rate-limit response.
        # Do not treat it as a successful ambiguous write.
        if (
            isinstance(original_error, TMSHTTPError)
            and not (
                500 <= original_error.status_code <= 599
            )
        ):
            raise

        # Read-after-write verification.
        try:

            shipment = await client.request(
                "GET",
                f"/v1/shipments/{awb}"
            )

        except Exception:
            # Preserve the original write failure.
            raise original_error

        if not isinstance(shipment, dict):
            raise original_error

        try:
            already_applied = verify(shipment, payload)
        except Exception:
            raise original_error

        if already_applied:

            return WriteResult(
                response=shipment,
                reconciled=True
            )

        # The action was not confirmed in the TMS.
        # Do not silently report success.
        raise original_error
