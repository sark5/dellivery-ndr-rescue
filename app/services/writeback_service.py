
import re

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.encryption import encrypt_json

from app.agent.policy.validator import resolve_delivery_date

from app.integrations.tms.idempotency import (
    generate_idempotency_key
)

from app.integrations.tms.errors import (
    TMSHTTPError,
    TMSConnectionError
)

from app.repositories.event_repository import (
    append_event,
    create_outbound_write
)


IST = ZoneInfo("Asia/Kolkata")


class WritebackValidationError(Exception):
    pass


class WriteUncertainError(Exception):
    pass


@dataclass(frozen=True)
class WritebackResult:

    action: str
    idempotency_key: str
    reconciled: bool


def get_nested_value(data: dict, path: str):

    current = data

    for part in path.split("."):

        if not isinstance(current, dict):
            return None

        if part not in current:
            return None

        current = current[part]

    return current


def find_matching_object(node, expected: dict) -> bool:
    """
    Search a shipment response for one object containing
    all expected key/value pairs.

    This is a conservative fallback. Adapt the response
    mapper to the actual observed TMS timeline schema.
    """

    if isinstance(node, dict):

        if all(
            key in node and node[key] == value
            for key, value in expected.items()
        ):
            return True

        return any(
            find_matching_object(value, expected)
            for value in node.values()
            if isinstance(value, (dict, list))
        )

    if isinstance(node, list):

        return any(
            find_matching_object(item, expected)
            for item in node
            if isinstance(item, (dict, list))
        )

    return False


def verify_action_in_shipment(
    action: str,
    shipment: dict,
    payload: dict
) -> bool:

    if action == "reattempt":

        return find_matching_object(
            shipment,
            {
                "date": payload["date"],
                "slot": payload["slot"]
            }
        )

    if action == "address_update":

        return find_matching_object(
            shipment,
            {
                "line1": payload["line1"],
                "landmark": payload["landmark"],
                "city": payload["city"],
                "pincode": payload["pincode"]
            }
        )

    if action == "prepaid":

        return (
            shipment.get("payment_mode") == "prepaid"
            or shipment.get("mode") == "prepaid"
            or find_matching_object(
                shipment,
                {"mode": "prepaid"}
            )
        )

    if action == "rto":

        statuses = {
            "RTO",
            "RTO_INITIATED",
            "RETURN_TO_ORIGIN"
        }

        if str(shipment.get("status", "")).upper() in statuses:
            return True

        return any(
            str(item.get("status", "")).upper() in statuses
            or str(item.get("event_type", "")).lower()
            in {"rto", "rto.initiated"}
            for item in shipment.get("timeline", [])
            if isinstance(item, dict)
        )

    if action == "opt_out":

        return (
            shipment.get("opted_out") is True
            or find_matching_object(
                shipment,
                {"opted_out": True}
            )
        )

    return False


class WritebackService:

    def __init__(self, db: Session, tms_client):

        self.db = db
        self.tms = tms_client

    async def _validate_payload(
        self,
        action: str,
        data: dict
    ) -> dict:

        if action == "reattempt":

            date_expression = (
                data.get("date")
                or data.get("date_expression")
            )

            delivery_date = resolve_delivery_date(
                date_expression,
                datetime.now(IST)
            )

            if not delivery_date:

                raise WritebackValidationError(
                    "Requested delivery date is invalid"
                )

            slot = data.get("slot")

            if slot not in {
                "morning",
                "afternoon",
                "evening"
            }:

                raise WritebackValidationError(
                    "Invalid delivery slot"
                )

            return {
                "date": delivery_date,
                "slot": slot,
                "note": "Customer confirmed through NDR Rescue"
            }

        if action == "address_update":

            required = [
                "line1",
                "landmark",
                "city",
                "pincode"
            ]

            for field in required:

                if not isinstance(data.get(field), str) or not data[field].strip():

                    raise WritebackValidationError(
                        f"Missing or invalid address field: {field}"
                    )

            pincode = data["pincode"].strip()

            if not re.fullmatch(r"[1-9][0-9]{5}", pincode):

                raise WritebackValidationError(
                    "A valid six-digit pincode is required"
                )

            serviceability_field = (
                settings.tms_pincode_serviceable_field
            )

            if not serviceability_field:

                raise WritebackValidationError(
                    "Pincode response mapping is not configured"
                )

            result = await self.tms.request(
                "GET",
                f"/v1/pincodes/{pincode}"
            )

            serviceable = get_nested_value(
                result,
                serviceability_field
            )

            if not isinstance(serviceable, bool):

                raise WritebackValidationError(
                    "TMS serviceability result is invalid"
                )

            if not serviceable:

                raise WritebackValidationError(
                    "This pincode is not serviceable"
                )

            return {
                "line1": data["line1"].strip(),
                "landmark": data["landmark"].strip(),
                "city": data["city"].strip(),
                "pincode": pincode
            }

        if action == "prepaid":

            return {"mode": "prepaid"}

        if action == "rto":

            return {
                "reason": "customer_confirmed"
            }

        if action == "opt_out":

            return {}

        raise WritebackValidationError(
            f"Unsupported TMS action: {action}"
        )

    async def execute(
        self,
        awb: str,
        action: str,
        data: dict,
        confirmation_version: int
    ) -> WritebackResult:

        # Validate before creating the write operation.
        payload = await self._validate_payload(
            action,
            data
        )

        key = generate_idempotency_key(
            awb=awb,
            action_type=action,
            payload=payload,
            confirmation_version=max(
                confirmation_version,
                1
            )
        )

        # Persist an encrypted write intent before
        # making the external API request.
        record = create_outbound_write(
            self.db,
            awb=awb,
            action_type=action,
            confirmation_version=max(
                confirmation_version,
                1
            ),
            idempotency_key=key,
            payload_ciphertext=encrypt_json(payload),
            payload_masked={
                "action": action,
                "slot": payload.get("slot"),
                "pincode": (
                    "[PINCODE_REDACTED]"
                    if payload.get("pincode")
                    else None
                )
            }
        )

        # Previously completed logical operation:
        # never issue the POST a second time.
        if record.status in {"SUCCEEDED", "RECONCILED"}:

            self.db.commit()

            return WritebackResult(
                action=action,
                idempotency_key=key,
                reconciled=record.status == "RECONCILED"
            )

        if record.status == "RECONCILIATION_REQUIRED":

            self.db.commit()

            raise WriteUncertainError(
                "Previous TMS operation requires reconciliation"
            )

        record.status = "PROCESSING"
        record.attempts += 1

        append_event(
            self.db,
            awb=awb,
            event_type="tms.write_attempted",
            actor="system",
            idempotency_key=key,
            payload_masked={
                "action": action
            }
        )

        # Commit before network IO.
        self.db.commit()

        endpoints = {
            "reattempt": (
                f"/v1/shipments/{awb}/reattempt"
            ),
            "address_update": (
                f"/v1/shipments/{awb}/address"
            ),
            "prepaid": (
                f"/v1/shipments/{awb}/payment-mode"
            ),
            "rto": (
                f"/v1/shipments/{awb}/rto"
            ),
            "opt_out": (
                f"/v1/shipments/{awb}/opt-out"
            )
        }

        endpoint = endpoints[action]

        try:

            await self.tms.request(
                "POST",
                endpoint,
                json=payload,
                idempotency_key=key
            )

        except (TMSHTTPError, TMSConnectionError) as original_error:

            ambiguous = (
                isinstance(original_error, TMSConnectionError)
                or original_error.status_code in {
                    408, 500, 502, 503, 504
                }
            )

            if not ambiguous:

                record.status = "FAILED"

                record.last_error_code = str(
                    original_error.status_code
                )

                append_event(
                    self.db,
                    awb=awb,
                    event_type="tms.write_failed",
                    actor="system",
                    idempotency_key=key,
                    payload_masked={
                        "action": action,
                        "error_code": record.last_error_code
                    }
                )

                self.db.commit()

                raise

            # The TMS may have processed the write,
            # even though its response was lost.
            try:

                shipment = await self.tms.request(
                    "GET",
                    f"/v1/shipments/{awb}"
                )

            except Exception:

                record.status = "RECONCILIATION_REQUIRED"

                self.db.commit()

                raise WriteUncertainError(
                    "Could not verify ambiguous TMS write"
                ) from original_error

            if not verify_action_in_shipment(
                action,
                shipment,
                payload
            ):

                record.status = "RECONCILIATION_REQUIRED"

                append_event(
                    self.db,
                    awb=awb,
                    event_type="tms.write_failed",
                    actor="system",
                    idempotency_key=key,
                    payload_masked={
                        "action": action,
                        "reason": "State could not be verified"
                    }
                )

                self.db.commit()

                raise WriteUncertainError(
                    "TMS outcome remains uncertain; human review required"
                ) from original_error

            # Successful read-after-timeout reconciliation.
            record.status = "RECONCILED"

            append_event(
                self.db,
                awb=awb,
                event_type="tms.write_reconciled",
                actor="system",
                idempotency_key=key,
                payload_masked={
                    "action": action
                }
            )

            self.db.commit()

            return WritebackResult(
                action=action,
                idempotency_key=key,
                reconciled=True
            )

        # Normal successful TMS response.
        record.status = "SUCCEEDED"
        record.last_error_code = None

        append_event(
            self.db,
            awb=awb,
            event_type="tms.write_succeeded",
            actor="system",
            idempotency_key=key,
            payload_masked={
                "action": action
            }
        )

        self.db.commit()

        return WritebackResult(
            action=action,
            idempotency_key=key,
            reconciled=False
        )
