from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.encryption import decrypt_json
from app.db.models import Conversation, OutboundWrite
from app.integrations.tms.errors import TMSConnectionError, TMSHTTPError
from app.repositories.event_repository import append_event
from app.services.writeback_service import verify_action_in_shipment

_ACTION_ENDPOINTS = {
    "reattempt": "/v1/shipments/{awb}/reattempt",
    "address_update": "/v1/shipments/{awb}/address",
    "prepaid": "/v1/shipments/{awb}/payment-mode",
    "rto": "/v1/shipments/{awb}/rto",
    "opt_out": "/v1/shipments/{awb}/opt-out",
}


@dataclass(frozen=True)
class RecoverySummary:
    reconciled: int
    retried_succeeded: int
    escalated: int


def _escalate_to_human(db: Session, record: OutboundWrite, reason: str) -> None:
    record.status = "RECONCILIATION_REQUIRED"
    conversation = db.scalar(
        select(Conversation)
        .where(Conversation.awb == record.awb)
        .order_by(Conversation.created_at.desc())
    )
    if conversation is not None:
        conversation.owner_mode = "HUMAN"
        conversation.state = "HUMAN_TAKEOVER"

    append_event(
        db,
        awb=record.awb,
        conversation_id=conversation.id if conversation else None,
        event_type="tms.write_escalated",
        actor="outbox_recovery",
        idempotency_key=record.idempotency_key,
        payload_masked={"action": record.action_type, "reason": reason},
    )


async def recover_pending_writes(db: Session, tms_client) -> RecoverySummary:
    """
    Recover interrupted PENDING or PROCESSING outbound TMS writes.

    Critical rule: never blindly retry a PROCESSING operation because the
    previous POST may have succeeded even though the response was lost.
    """
    records = list(
        db.scalars(
            select(OutboundWrite)
            .where(OutboundWrite.status.in_(["PENDING", "PROCESSING"]))
            .order_by(OutboundWrite.created_at, OutboundWrite.id)
        ).all()
    )

    reconciled = 0
    retried_succeeded = 0
    escalated = 0

    for record in records:
        payload = decrypt_json(record.payload_ciphertext)

        append_event(
            db,
            awb=record.awb,
            event_type="tms.recovery_attempted",
            actor="outbox_recovery",
            idempotency_key=record.idempotency_key,
            payload_masked={"action": record.action_type, "previous_status": record.status},
        )

        if record.status == "PROCESSING":
            try:
                shipment = await tms_client.request("GET", f"/v1/shipments/{record.awb}")
                if verify_action_in_shipment(record.action_type, shipment, payload):
                    record.status = "RECONCILED"
                    append_event(
                        db,
                        awb=record.awb,
                        event_type="tms.write_reconciled",
                        actor="outbox_recovery",
                        idempotency_key=record.idempotency_key,
                        payload_masked={"action": record.action_type},
                    )
                    reconciled += 1
                    db.commit()
                    continue
            except Exception:
                pass

            _escalate_to_human(db, record, "Interrupted PROCESSING write could not be verified")
            escalated += 1
            db.commit()
            continue

        # record.status == "PENDING": safe to issue POST with original idempotency key.
        endpoint_tpl = _ACTION_ENDPOINTS.get(record.action_type)
        if not endpoint_tpl:
            _escalate_to_human(db, record, f"Unsupported action type: {record.action_type}")
            escalated += 1
            db.commit()
            continue

        record.status = "PROCESSING"
        record.attempts += 1
        db.commit()

        try:
            await tms_client.request(
                "POST",
                endpoint_tpl.format(awb=record.awb),
                json=payload,
                idempotency_key=record.idempotency_key,
            )
            record.status = "SUCCEEDED"
            record.last_error_code = None
            append_event(
                db,
                awb=record.awb,
                event_type="tms.write_succeeded",
                actor="outbox_recovery",
                idempotency_key=record.idempotency_key,
                payload_masked={"action": record.action_type},
            )
            retried_succeeded += 1
            db.commit()
        except (TMSHTTPError, TMSConnectionError) as exc:
            try:
                shipment = await tms_client.request("GET", f"/v1/shipments/{record.awb}")
                if verify_action_in_shipment(record.action_type, shipment, payload):
                    record.status = "RECONCILED"
                    append_event(
                        db,
                        awb=record.awb,
                        event_type="tms.write_reconciled",
                        actor="outbox_recovery",
                        idempotency_key=record.idempotency_key,
                        payload_masked={"action": record.action_type},
                    )
                    reconciled += 1
                    db.commit()
                    continue
            except Exception:
                pass

            record.last_error_code = str(getattr(exc, "status_code", "CONNECTION_ERROR"))
            _escalate_to_human(db, record, "Recovery retry failed or remained ambiguous")
            escalated += 1
            db.commit()

    return RecoverySummary(
        reconciled=reconciled,
        retried_succeeded=retried_succeeded,
        escalated=escalated,
    )
