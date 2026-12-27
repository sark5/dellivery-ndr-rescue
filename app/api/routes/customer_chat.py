import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.factory import create_agent_runtime
from app.agent.intent_classifier import Intent, classify_intent
from app.agent.session_persistence import encrypt_session, restore_session
from app.agent.state_machine import ConversationState, Event, transition
from app.api.routes.eval import find_open_ndr, persist_message, save_session
from app.core.config import settings
from app.core.encryption import decrypt_text, encrypt_text
from app.db.database import get_db
from app.db.models import BrandConfig, Conversation, CustomerSession, Message
from app.integrations.tms import TMSClient
from app.integrations.tms.errors import TMSConnectionError, TMSHTTPError
from app.integrations.tms.pagination import PaginationError
from app.repositories.event_repository import append_event
from app.repositories.shipment_repository import upsert_ndr, upsert_shipment
from app.services.writeback_service import WritebackService

router = APIRouter(prefix="/api/chat", tags=["Customer Chat"])

_SESSION_TTL_HOURS = 72
_TERMINAL_STATES = {
    ConversationState.OPTED_OUT.value,
    ConversationState.CLOSED_ABUSE.value,
    ConversationState.CLOSED_RTO.value,
    ConversationState.EXPIRED_NO_REPLY.value,
}


class ChatStartRequest(BaseModel):
    awb: str = Field(..., min_length=1, max_length=100)
    tms_api_key: SecretStr


class ChatMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _extract_token(
    authorization: str | None = Header(default=None),
    x_customer_token: str | None = Header(default=None),
) -> str:
    if x_customer_token and x_customer_token.strip():
        return x_customer_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token:
            return token
    raise HTTPException(status_code=401, detail="Customer session token is required")


def _require_valid_session(
    db: Session,
    conversation_id: str,
    raw_token: str,
) -> tuple[Conversation, CustomerSession]:
    token_hash = _hash_token(raw_token)
    customer_session = db.scalar(
        select(CustomerSession).where(
            CustomerSession.conversation_id == conversation_id,
            CustomerSession.token_hash == token_hash,
        )
    )
    if customer_session is None or customer_session.revoked:
        raise HTTPException(status_code=401, detail="Invalid or revoked session token")

    now = datetime.now(timezone.utc)
    expires_at = customer_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        customer_session.revoked = True
        db.commit()
        raise HTTPException(status_code=401, detail="Customer session expired")

    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    if conversation.state in _TERMINAL_STATES or conversation.opted_out:
        customer_session.revoked = True
        db.commit()

    return conversation, customer_session


def _revoke_if_terminal(db: Session, conversation: Conversation, customer_session: CustomerSession) -> None:
    if conversation.state in _TERMINAL_STATES or conversation.opted_out:
        customer_session.revoked = True
        db.flush()


@router.post("/conversations")
async def start_customer_chat(
    body: ChatStartRequest,
    db: Session = Depends(get_db),
):
    awb = body.awb.strip()
    api_key = body.tms_api_key.get_secret_value().strip()
    if not api_key:
        raise HTTPException(status_code=422, detail="TMS API key is required")

    try:
        encrypted_key = encrypt_text(api_key)
    except Exception:
        raise HTTPException(status_code=503, detail="Secure credential storage is unavailable")

    runtime = create_agent_runtime()
    try:
        async with TMSClient(
            base_url=settings.tms_base_url,
            api_key=api_key,
            timeout=settings.tms_timeout_seconds,
            max_retries=settings.tms_max_retries,
            requests_per_second=settings.tms_requests_per_second,
        ) as tms:
            ndr = await find_open_ndr(tms, awb)
            if ndr is None:
                raise HTTPException(status_code=404, detail="No open NDR found for this AWB")
            await tms.request("GET", f"/v1/shipments/{awb}")

        reason_code = ndr.get("reason_code")
        if not isinstance(reason_code, str) or not reason_code:
            raise HTTPException(status_code=502, detail="TMS NDR does not contain a valid reason code")

        language = ndr.get("language", "en")
        if language not in {"en", "hi", "hinglish", "ta"}:
            language = "en"

        session, opening = runtime.agent.rule_agent.start(
            awb=awb,
            reason_code=reason_code,
            language=language,
        )

        raw_token = secrets.token_urlsafe(32)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=_SESSION_TTL_HOURS)

        upsert_shipment(db, awb=awb, status="NDR_OPEN", payment_mode="cod", preferred_language=language)
        upsert_ndr(
            db,
            awb=awb,
            ndr_id=ndr[settings.tms_ndr_id_field],
            reason_code=reason_code,
            status="open",
            attempt_no=ndr.get("attempt_no", 1),
        )

        conversation = Conversation(
            id=session.conversation_id,
            awb=awb,
            reason_code=reason_code,
            language=session.language,
            state=session.state.value,
            owner_mode="AI",
            agent_state_ciphertext=encrypt_session(session),
            tms_api_key_ciphertext=encrypted_key,
            last_message_at=datetime.now(timezone.utc),
        )
        db.add(conversation)
        db.flush()

        db.add(
            CustomerSession(
                conversation_id=conversation.id,
                token_hash=_hash_token(raw_token),
                expires_at=expires_at,
            )
        )

        persist_message(db, conversation.id, awb, "OUTBOUND", opening.text, language)
        append_event(
            db,
            awb=awb,
            conversation_id=conversation.id,
            event_type="ndr.ingested",
            actor="customer_chat",
            payload_masked={"reason_code": reason_code},
        )
        db.commit()

        return {
            "conversation_id": conversation.id,
            "session_token": raw_token,
            "state": conversation.state,
            "owner_mode": conversation.owner_mode,
            "messages": [{"text": opening.text}],
        }
    except HTTPException:
        db.rollback()
        raise
    except TMSHTTPError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code if exc.status_code in {401, 403, 404, 422} else 502,
            detail=f"TMS request failed ({exc.status_code})",
        )
    except (TMSConnectionError, PaginationError):
        db.rollback()
        raise HTTPException(status_code=502, detail="Unable to retrieve NDR from TMS")
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to start customer chat")
    finally:
        await runtime.close()


@router.get("/conversations/{conversation_id}/messages")
def poll_customer_messages(
    conversation_id: str,
    authorization: str | None = Header(default=None),
    x_customer_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    raw_token = _extract_token(authorization=authorization, x_customer_token=x_customer_token)
    conversation, _ = _require_valid_session(db, conversation_id, raw_token)

    rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
        ).all()
    )

    return {
        "conversation_id": conversation.id,
        "state": conversation.state,
        "owner_mode": conversation.owner_mode,
        "messages": [
            {
                "id": row.id,
                "direction": row.direction,
                "text": row.content_masked,
                "language": row.language,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
    }


@router.post("/conversations/{conversation_id}/messages")
async def send_customer_chat_message(
    conversation_id: str,
    body: ChatMessageRequest,
    authorization: str | None = Header(default=None),
    x_customer_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    raw_token = _extract_token(authorization=authorization, x_customer_token=x_customer_token)
    conversation, customer_session = _require_valid_session(db, conversation_id, raw_token)

    if customer_session.revoked or conversation.opted_out:
        raise HTTPException(status_code=403, detail="Conversation session is closed")

    incoming_intent = classify_intent(body.text)

    if conversation.owner_mode == "HUMAN" and incoming_intent != Intent.STOP:
        persist_message(db, conversation_id, conversation.awb, "INBOUND", body.text, conversation.language)
        conversation.last_message_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "conversation_id": conversation.id,
            "state": conversation.state,
            "owner_mode": conversation.owner_mode,
            "messages": [],
        }

    if not conversation.agent_state_ciphertext:
        raise HTTPException(status_code=500, detail="Conversation state is unavailable")

    session = restore_session(conversation.agent_state_ciphertext)
    runtime = create_agent_runtime()

    try:
        if incoming_intent == Intent.STOP:
            session.state = transition(session.state, Event.STOP)
            conversation.opted_out = True
            save_session(db, conversation, session)
            persist_message(db, conversation_id, conversation.awb, "INBOUND", body.text, session.language)
            db.commit()
        else:
            persist_message(db, conversation_id, conversation.awb, "INBOUND", body.text, session.language)

        encrypted_api_key = conversation.tms_api_key_ciphertext
        if not encrypted_api_key:
            raise HTTPException(status_code=503, detail="Conversation TMS credentials are unavailable")
        api_key = decrypt_text(encrypted_api_key)

        brand_actions = ["reattempt", "address_update", "prepaid", "rto"]
        if conversation.brand_id:
            config = db.get(BrandConfig, conversation.brand_id)
            if config:
                brand_actions = config.allowed_actions

        async with TMSClient(
            base_url=settings.tms_base_url,
            api_key=api_key,
            timeout=settings.tms_timeout_seconds,
            max_retries=settings.tms_max_retries,
            requests_per_second=settings.tms_requests_per_second,
        ) as tms:
            if incoming_intent == Intent.STOP:
                reply = "You are opted out of automated delivery messages."
                try:
                    service = WritebackService(db, tms)
                    await service.execute(
                        awb=conversation.awb,
                        action="opt_out",
                        data={},
                        confirmation_version=max(session.confirmation_version, 1),
                    )
                except Exception:
                    pass
            else:
                result = await runtime.agent.handle(
                    session,
                    body.text,
                    brand_id=conversation.brand_id or "default",
                    allowed_actions=brand_actions,
                )
                reply = result.response.text

                if result.response.action:
                    save_session(db, conversation, session)
                    db.commit()
                    try:
                        service = WritebackService(db, tms)
                        action = result.response.action
                        await service.execute(
                            awb=conversation.awb,
                            action=action["action"],
                            data=action["data"],
                            confirmation_version=action["confirmation_version"],
                        )
                        completed = runtime.agent.rule_agent.mark_write_succeeded(session)
                        reply = completed.text
                    except Exception:
                        session.state = transition(session.state, Event.HUMAN_TAKEOVER)
                        conversation.owner_mode = "HUMAN"
                        reply = (
                            "We could not safely confirm the delivery "
                            "update. Our support team will review it."
                        )
                elif result.response.intent == "HUMAN_HANDOFF":
                    conversation.owner_mode = "HUMAN"

            if reply:
                persist_message(db, conversation_id, conversation.awb, "OUTBOUND", reply, session.language)

        save_session(db, conversation, session)
        _revoke_if_terminal(db, conversation, customer_session)
        db.commit()

        return {
            "conversation_id": conversation.id,
            "state": conversation.state,
            "owner_mode": conversation.owner_mode,
            "messages": [{"text": reply}] if reply else [],
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to process customer message")
    finally:
        await runtime.close()
