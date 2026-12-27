import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.repositories.event_repository import append_event
from app.repositories.shipment_repository import upsert_ndr, upsert_shipment

router = APIRouter(prefix="/api/webhooks", tags=["Webhooks"])


class TMSWebhookEvent(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=100)
    awb: str = Field(..., min_length=1, max_length=100)
    ndr_id: str | None = Field(default=None, max_length=100)
    reason_code: str | None = Field(default=None, max_length=100)
    attempt_no: int = Field(default=1, ge=1)
    language: str | None = Field(default="en", max_length=30)
    payment_mode: str = Field(default="cod", max_length=30)


def _verify_webhook_secret(x_tms_webhook_secret: str | None = Header(default=None)):
    expected = settings.tms_webhook_secret.strip()
    if not expected:
        return
    if not x_tms_webhook_secret or not hmac.compare_digest(x_tms_webhook_secret.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


@router.post("/tms", dependencies=[Depends(_verify_webhook_secret)])
def ingest_tms_webhook(body: TMSWebhookEvent, db: Session = Depends(get_db)):
    event_type = body.event_type.strip().lower()
    awb = body.awb.strip()

    if event_type in {"ndr.opened", "ndr.created"}:
        upsert_shipment(
            db,
            awb=awb,
            status="NDR_OPEN",
            payment_mode=body.payment_mode,
            preferred_language=body.language or "en",
        )
        upsert_ndr(
            db,
            awb=awb,
            ndr_id=body.ndr_id or f"NDR-{awb}-{body.attempt_no}",
            reason_code=body.reason_code or "CUSTOMER_NOT_REACHABLE",
            status="open",
            attempt_no=body.attempt_no,
        )
    elif event_type == "shipment.delivered":
        upsert_shipment(db, awb=awb, status="DELIVERED")
        if body.ndr_id:
            upsert_ndr(
                db,
                awb=awb,
                ndr_id=body.ndr_id,
                reason_code=body.reason_code or "CUSTOMER_NOT_REACHABLE",
                status="closed",
                attempt_no=body.attempt_no,
            )
    elif event_type in {"shipment.rto", "rto.initiated"}:
        upsert_shipment(db, awb=awb, status="RTO")
        if body.ndr_id:
            upsert_ndr(
                db,
                awb=awb,
                ndr_id=body.ndr_id,
                reason_code=body.reason_code or "CUSTOMER_NOT_REACHABLE",
                status="closed",
                attempt_no=body.attempt_no,
            )

    append_event(
        db,
        awb=awb,
        event_type=event_type,
        actor="tms_webhook",
        payload_masked={"ndr_id": body.ndr_id, "attempt_no": body.attempt_no},
    )
    db.commit()
    return {"status": "accepted", "awb": awb, "event_type": event_type}
