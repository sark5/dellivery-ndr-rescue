
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Shipment, NDR


def get_shipment(db: Session, awb: str):

    return db.get(Shipment, awb)


def upsert_shipment(
    db: Session,
    *,
    awb: str,
    brand_id: str | None = None,
    status: str = "NDR_OPEN",
    payment_mode: str = "cod",
    cod_amount=None,
    preferred_language: str | None = None
):

    shipment = db.get(Shipment, awb)

    if shipment is None:

        shipment = Shipment(
            awb=awb,
            brand_id=brand_id,
            status=status,
            payment_mode=payment_mode,
            cod_amount=cod_amount,
            preferred_language=preferred_language
        )

        db.add(shipment)

    else:

        if brand_id is not None:
            shipment.brand_id = brand_id

        shipment.status = status
        shipment.payment_mode = payment_mode

        if cod_amount is not None:
            shipment.cod_amount = cod_amount

        if preferred_language is not None:
            shipment.preferred_language = preferred_language

    db.flush()

    return shipment


def get_ndr_by_external_id(
    db: Session,
    awb: str,
    ndr_id: str
):

    statement = select(NDR).where(
        NDR.awb == awb,
        NDR.ndr_id == ndr_id
    )

    return db.scalar(statement)


def upsert_ndr(
    db: Session,
    *,
    awb: str,
    ndr_id: str,
    reason_code: str,
    status: str = "open",
    attempt_no: int = 1
):

    ndr = get_ndr_by_external_id(
        db,
        awb,
        ndr_id
    )

    if ndr is None:

        ndr = NDR(
            awb=awb,
            ndr_id=ndr_id,
            reason_code=reason_code,
            status=status,
            attempt_no=attempt_no
        )

        db.add(ndr)

    else:

        ndr.reason_code = reason_code
        ndr.status = status
        ndr.attempt_no = attempt_no

    db.flush()

    return ndr
