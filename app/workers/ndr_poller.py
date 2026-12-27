from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import NDR
from app.repositories.event_repository import append_event
from app.repositories.shipment_repository import upsert_ndr, upsert_shipment
from app.services.ndr_service import NDRService


async def poll_open_ndrs(db: Session, tms_client) -> int:
    """Poll TMS for open NDRs and ingest any records missed by webhooks."""
    service = NDRService(tms_client)
    records = await service.get_open_ndrs()

    ingested = 0
    for record in records:
        awb = record.get(settings.tms_ndr_awb_field)
        ndr_id = record.get(settings.tms_ndr_id_field)
        if not awb or not ndr_id:
            continue

        existing = db.scalar(
            select(NDR).where(NDR.awb == awb, NDR.ndr_id == ndr_id)
        )
        is_new = existing is None

        upsert_shipment(
            db,
            awb=awb,
            status="NDR_OPEN",
            payment_mode=record.get("payment_mode", "cod"),
            preferred_language=record.get("language", "en"),
        )
        upsert_ndr(
            db,
            awb=awb,
            ndr_id=ndr_id,
            reason_code=record.get("reason_code", "CUSTOMER_NOT_REACHABLE"),
            status="open",
            attempt_no=record.get("attempt_no", 1),
        )
        if is_new:
            append_event(
                db,
                awb=awb,
                event_type="ndr.ingested",
                actor="ndr_poller",
                payload_masked={"ndr_id": ndr_id},
            )
            ingested += 1

    db.commit()
    return ingested
