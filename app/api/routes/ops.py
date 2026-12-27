import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.pii_masking import mask_pii
from app.db.database import get_db
from app.db.models import Conversation, Message, NDR, Shipment, ShipmentEvent
from app.repositories.event_repository import append_event, get_shipment_timeline

router = APIRouter(prefix="/api/ops", tags=["Operations"])


class TakeoverRequest(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=100)


class HumanReplyRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


def require_ops_token(x_ops_token: str | None = Header(default=None)):
    expected = settings.ops_api_token.strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Operations token is not configured")
    if not x_ops_token or not hmac.compare_digest(x_ops_token.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid operations token")


@router.get("/metrics", dependencies=[Depends(require_ops_token)])
def get_ops_metrics(db: Session = Depends(get_db)):
    total_ndrs = db.scalar(select(func.count(NDR.id))) or 0
    contacted = db.scalar(select(func.count(Conversation.id))) or 0
    resolved = (
        db.scalar(
            select(func.count(Conversation.id)).where(
                Conversation.state.in_(["RESOLVED", "CLOSED_RTO"])
            )
        )
        or 0
    )
    reattempts_proposed = (
        db.scalar(
            select(func.count(ShipmentEvent.id)).where(
                ShipmentEvent.event_type == "tms.write_succeeded"
            )
        )
        or 0
    )
    # Verified rescue counts only shipments with an actual verified delivery.
    verified_rescued = (
        db.scalar(
            select(func.count(Shipment.awb)).where(
                Shipment.status == "DELIVERED"
            )
        )
        or 0
    )
    rescued_pct = round((verified_rescued / total_ndrs) * 100, 1) if total_ndrs else 0.0

    resolved_convs = list(
        db.scalars(
            select(Conversation).where(
                Conversation.state.in_(["RESOLVED", "CLOSED_RTO"])
            )
        ).all()
    )
    if resolved_convs:
        total_minutes = sum(
            max((c.updated_at - c.created_at).total_seconds(), 0.0) / 60.0
            for c in resolved_convs
            if c.updated_at and c.created_at
        )
        avg_time_to_resolve_minutes = round(total_minutes / len(resolved_convs), 1)
    else:
        avg_time_to_resolve_minutes = 0.0

    return {
        "total_ndrs": total_ndrs,
        "contacted": contacted,
        "resolved": resolved,
        "reattempts_proposed": reattempts_proposed,
        "verified_rescued": verified_rescued,
        "rescued_pct": rescued_pct,
        "avg_time_to_resolve_minutes": avg_time_to_resolve_minutes,
    }


@router.get("/ndrs", dependencies=[Depends(require_ops_token)])
def list_ndrs(
    awb: str | None = Query(default=None),
    status: str | None = Query(default=None),
    reason: str | None = Query(default=None),
    language: str | None = Query(default=None),
    owner_mode: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(NDR).order_by(NDR.created_at.desc(), NDR.id)
    if awb:
        stmt = stmt.where(NDR.awb.ilike(f"%{awb.strip()}%"))
    if status:
        stmt = stmt.where(NDR.status == status.strip())
    if reason:
        stmt = stmt.where(NDR.reason_code.ilike(f"%{reason.strip()}%"))

    ndrs = list(db.scalars(stmt).all())

    items = []
    for ndr in ndrs:
        conv = db.scalar(
            select(Conversation)
            .where(Conversation.awb == ndr.awb)
            .order_by(Conversation.created_at.desc())
        )
        if language and (conv is None or conv.language != language):
            continue
        if owner_mode and (conv is None or conv.owner_mode != owner_mode):
            continue
        items.append(
            {
                "awb": ndr.awb,
                "ndr_id": ndr.ndr_id,
                "reason_code": ndr.reason_code,
                "status": ndr.status,
                "attempt_no": ndr.attempt_no,
                "conversation_id": conv.id if conv else None,
                "language": conv.language if conv else None,
                "conversation_state": conv.state if conv else None,
                "owner_mode": conv.owner_mode if conv else None,
            }
        )

    start = (page - 1) * per_page
    paged = items[start : start + per_page]
    return {"items": paged, "total": len(items), "page": page, "per_page": per_page}


@router.get("/conversations/{conversation_id}", dependencies=[Depends(require_ops_token)])
def get_conversation_detail(conversation_id: str, db: Session = Depends(get_db)):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
        ).all()
    )
    timeline = get_shipment_timeline(db, conversation.awb)

    return {
        "conversation": {
            "id": conversation.id,
            "awb": conversation.awb,
            "state": conversation.state,
            "owner_mode": conversation.owner_mode,
            "language": conversation.language,
            "assigned_agent_id": conversation.assigned_agent_id,
            "opted_out": conversation.opted_out,
        },
        "messages": [
            {
                "id": m.id,
                "direction": m.direction,
                "text": m.content_masked,
                "language": m.language,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
        "timeline": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "actor": e.actor,
                "payload_masked": e.payload_masked,
                "created_at": e.created_at.isoformat(),
            }
            for e in timeline
        ],
    }


@router.post("/conversations/{conversation_id}/takeover", dependencies=[Depends(require_ops_token)])
def takeover_conversation(
    conversation_id: str,
    body: TakeoverRequest,
    db: Session = Depends(get_db),
):
    agent_id = body.agent_id.strip()
    result = db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id, Conversation.owner_mode != "HUMAN")
        .values(owner_mode="HUMAN", assigned_agent_id=agent_id)
    )
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    if result.rowcount == 0 and conversation.owner_mode == "HUMAN":
        raise HTTPException(status_code=409, detail="Conversation is already owned by a human agent")

    append_event(
        db,
        awb=conversation.awb,
        conversation_id=conversation.id,
        event_type="conversation.takeover",
        actor="human_agent",
        payload_masked={"agent_id": agent_id},
    )
    db.commit()
    return {"conversation_id": conversation.id, "owner_mode": "HUMAN", "assigned_agent_id": agent_id}


@router.post("/conversations/{conversation_id}/release", dependencies=[Depends(require_ops_token)])
def release_conversation(conversation_id: str, db: Session = Depends(get_db)):
    result = db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id, Conversation.owner_mode == "HUMAN")
        .values(owner_mode="AI", assigned_agent_id=None)
    )
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    if result.rowcount == 0 and conversation.owner_mode != "HUMAN":
        raise HTTPException(status_code=409, detail="Conversation is not in HUMAN mode")

    append_event(
        db,
        awb=conversation.awb,
        conversation_id=conversation.id,
        event_type="conversation.released",
        actor="human_agent",
        payload_masked={},
    )
    db.commit()
    return {"conversation_id": conversation.id, "owner_mode": "AI"}


@router.post("/conversations/{conversation_id}/messages", dependencies=[Depends(require_ops_token)])
def send_human_reply(
    conversation_id: str,
    body: HumanReplyRequest,
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conversation.owner_mode != "HUMAN":
        raise HTTPException(status_code=409, detail="Take over conversation before sending human replies")

    masked = mask_pii(body.text.strip())
    msg = Message(
        conversation_id=conversation.id,
        direction="OUTBOUND",
        content_masked=masked,
        language=conversation.language,
    )
    db.add(msg)
    append_event(
        db,
        awb=conversation.awb,
        conversation_id=conversation.id,
        event_type="msg.outbound",
        actor="human_agent",
        payload_masked={"direction": "OUTBOUND", "message": masked},
    )
    db.commit()
    return {"id": msg.id, "conversation_id": conversation.id, "text": masked}
