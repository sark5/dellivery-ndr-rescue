
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.encryption import (
    encrypt_text,
    decrypt_text
)

from app.core.pii_masking import mask_pii

from app.db.database import get_db

from app.db.models import (
    Conversation,
    Message,
    BrandConfig
)

from app.repositories.shipment_repository import (
    upsert_shipment,
    upsert_ndr
)

from app.repositories.event_repository import append_event

from app.agent.factory import create_agent_runtime

from app.agent.session_persistence import (
    encrypt_session,
    restore_session
)

from app.agent.state_machine import (
    ConversationState,
    Event,
    transition
)

from app.agent.intent_classifier import (
    classify_intent,
    Intent
)

from app.schemas.eval import (
    EvalStartRequest,
    EvalMessageRequest
)

from app.integrations.tms import TMSClient

from app.integrations.tms.pagination import (
    parse_ndr_page,
    PaginationError
)

from app.integrations.tms.errors import (
    TMSHTTPError,
    TMSConnectionError
)

from app.services.writeback_service import (
    WritebackService,
    WritebackValidationError,
    WriteUncertainError
)


router = APIRouter(
    prefix="/api/eval",
    tags=["Evaluation"]
)


def require_eval_enabled():

    if not settings.eval_hooks:

        raise HTTPException(
            status_code=404,
            detail="Evaluation endpoints are disabled"
        )


def persist_message(
    db: Session,
    conversation_id: str,
    awb: str,
    direction: str,
    content: str,
    language: str
):

    masked = mask_pii(content)

    message = Message(
        conversation_id=conversation_id,
        direction=direction,
        content_masked=masked,
        language=language
    )

    db.add(message)

    append_event(
        db,
        awb=awb,
        conversation_id=conversation_id,
        event_type=(
            "msg.inbound"
            if direction == "INBOUND"
            else "msg.outbound"
        ),
        actor=(
            "customer"
            if direction == "INBOUND"
            else "ai_agent"
        ),
        payload_masked={
            "direction": direction,
            "message": masked
        }
    )


def save_session(
    db: Session,
    conversation: Conversation,
    session
):

    conversation.state = session.state.value

    conversation.language = session.language

    conversation.agent_state_ciphertext = (
        encrypt_session(session)
    )

    if session.state == ConversationState.OPTED_OUT:

        conversation.opted_out = True

    if session.state == ConversationState.HUMAN_TAKEOVER:

        conversation.owner_mode = "HUMAN"

    conversation.last_message_at = __import__(
        "datetime"
    ).datetime.now(
        __import__("datetime").timezone.utc
    )


async def find_open_ndr(
    tms,
    awb: str
):

    records_field = (
        settings.tms_ndr_records_field.strip()
    )

    if not records_field:

        raise HTTPException(
            status_code=503,
            detail="TMS NDR response mapping is not configured"
        )

    page = 1
    visited = set()

    while page is not None:

        if page in visited or len(visited) >= 1000:

            raise HTTPException(
                status_code=502,
                detail="Invalid TMS pagination"
            )

        visited.add(page)

        payload = await tms.request(
            "GET",
            "/v1/ndr",
            params={
                "status": "open",
                "awb": awb,
                "page": page,
                "per_page": 50
            }
        )

        parsed = parse_ndr_page(
            payload,
            records_field
        )

        for record in parsed.records:

            if record.get(
                settings.tms_ndr_awb_field
            ) == awb:

                return record

        page = parsed.next_page

    return None


@router.post("/conversations")
async def start_evaluation_conversation(
    body: EvalStartRequest,
    db: Session = Depends(get_db)
):

    require_eval_enabled()

    awb = body.awb.strip()

    api_key = body.tms_api_key.get_secret_value()

    if not api_key:

        raise HTTPException(
            status_code=422,
            detail="TMS API key is required"
        )

    try:

        # Check encryption configuration before starting
        # a TMS conversation.
        encrypted_key = encrypt_text(api_key)

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Secure credential storage is unavailable"
        )

    runtime = create_agent_runtime()

    try:

        async with TMSClient(
            base_url=settings.tms_base_url,
            api_key=api_key,
            timeout=settings.tms_timeout_seconds,
            max_retries=settings.tms_max_retries,
            requests_per_second=settings.tms_requests_per_second
        ) as tms:

            ndr = await find_open_ndr(
                tms,
                awb
            )

            if ndr is None:

                raise HTTPException(
                    status_code=404,
                    detail="No open NDR found for this AWB"
                )

            shipment = await tms.request(
                "GET",
                f"/v1/shipments/{awb}"
            )

        reason_code = ndr.get("reason_code")

        if not isinstance(reason_code, str) or not reason_code:

            raise HTTPException(
                status_code=502,
                detail="TMS NDR does not contain a valid reason code"
            )

        language = ndr.get("language", "en")

        if language not in {
            "en", "hi", "hinglish", "ta"
        }:

            language = "en"

        session, opening = runtime.agent.rule_agent.start(
            awb=awb,
            reason_code=reason_code,
            language=language
        )

        # One transaction creates local shipment,
        # NDR and persistent conversation.
        try:

            upsert_shipment(
                db,
                awb=awb,
                status="NDR_OPEN",
                payment_mode="cod",
                preferred_language=language
            )

            upsert_ndr(
                db,
                awb=awb,
                ndr_id=ndr[
                    settings.tms_ndr_id_field
                ],
                reason_code=reason_code,
                status="open",
                attempt_no=ndr.get("attempt_no", 1)
            )

            conversation = Conversation(
                id=session.conversation_id,
                awb=awb,
                reason_code=reason_code,
                language=session.language,
                state=session.state.value,
                owner_mode="AI",
                agent_state_ciphertext=encrypt_session(
                    session
                ),
                tms_api_key_ciphertext=encrypted_key
            )

            db.add(conversation)

            persist_message(
                db,
                conversation.id,
                awb,
                "OUTBOUND",
                opening.text,
                language
            )

            append_event(
                db,
                awb=awb,
                conversation_id=conversation.id,
                event_type="ndr.ingested",
                actor="tms_webhook",
                payload_masked={
                    "reason_code": reason_code
                }
            )

            db.commit()

        except Exception:

            db.rollback()

            raise

        return {
            "conversation_id": conversation.id,
            "messages": [
                {"text": opening.text}
            ]
        }

    except HTTPException:
        raise

    except TMSHTTPError as exc:

        raise HTTPException(
            status_code=exc.status_code
            if exc.status_code in {401, 403, 404, 422}
            else 502,
            detail="TMS request failed"
        )

    except (TMSConnectionError, PaginationError):

        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve NDR from TMS"
        )

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to start evaluation conversation"
        )

    finally:

        await runtime.close()


@router.post("/conversations/{conversation_id}/messages")
async def send_evaluation_message(
    conversation_id: str,
    body: EvalMessageRequest,
    db: Session = Depends(get_db)
):

    require_eval_enabled()

    conversation = db.get(
        Conversation,
        conversation_id
    )

    if conversation is None:

        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    # Persisted opt-out is authoritative.
    if conversation.opted_out:

        return {"messages": []}

    incoming_intent = classify_intent(body.text)

    # Human owns this conversation, except that STOP
    # must still be processed immediately.
    if (
        conversation.owner_mode == "HUMAN"
        and incoming_intent != Intent.STOP
    ):

        return {"messages": []}

    if not conversation.agent_state_ciphertext:

        raise HTTPException(
            status_code=500,
            detail="Conversation state is unavailable"
        )

    try:

        session = restore_session(
            conversation.agent_state_ciphertext
        )

    except Exception:

        raise HTTPException(
            status_code=500,
            detail="Conversation state could not be restored"
        )

    runtime = create_agent_runtime()

    try:

        # Persist STOP locally before making any network call.
        if incoming_intent == Intent.STOP:

            session.state = transition(
                session.state,
                Event.STOP
            )

            conversation.opted_out = True

            save_session(
                db,
                conversation,
                session
            )

            persist_message(
                db,
                conversation_id,
                conversation.awb,
                "INBOUND",
                body.text,
                session.language
            )

            db.commit()

        else:

            persist_message(
                db,
                conversation_id,
                conversation.awb,
                "INBOUND",
                body.text,
                session.language
            )

        encrypted_api_key = (
            conversation.tms_api_key_ciphertext
        )

        if not encrypted_api_key:

            raise HTTPException(
                status_code=503,
                detail="Conversation TMS credentials are unavailable"
            )

        api_key = decrypt_text(
            encrypted_api_key
        )

        brand_actions = [
            "reattempt",
            "address_update",
            "prepaid",
            "rto"
        ]

        if conversation.brand_id:

            config = db.get(
                BrandConfig,
                conversation.brand_id
            )

            if config:

                brand_actions = config.allowed_actions

        async with TMSClient(
            base_url=settings.tms_base_url,
            api_key=api_key,
            timeout=settings.tms_timeout_seconds,
            max_retries=settings.tms_max_retries,
            requests_per_second=settings.tms_requests_per_second
        ) as tms:

            # STOP requires only the local state change above
            # to block future automation. TMS opt-out is
            # attempted synchronously as well.
            if incoming_intent == Intent.STOP:

                reply = (
                    "You are opted out of automated delivery messages."
                )

                try:

                    service = WritebackService(db, tms)

                    await service.execute(
                        awb=conversation.awb,
                        action="opt_out",
                        data={},
                        confirmation_version=max(
                            session.confirmation_version,
                            1
                        )
                    )

                except Exception:

                    # Local opt-out remains authoritative.
                    # Outbox status/timeline retain the
                    # unresolved external operation.
                    pass

            else:

                result = await runtime.agent.handle(
                    session,
                    body.text,
                    brand_id=conversation.brand_id or "default",
                    allowed_actions=brand_actions
                )

                reply = result.response.text

                if result.response.action:

                    save_session(
                        db,
                        conversation,
                        session
                    )

                    # Commit the WRITING_TMS state before
                    # making the external write.
                    db.commit()

                    try:

                        service = WritebackService(
                            db,
                            tms
                        )

                        action = result.response.action

                        await service.execute(
                            awb=conversation.awb,
                            action=action["action"],
                            data=action["data"],
                            confirmation_version=action[
                                "confirmation_version"
                            ]
                        )

                        completed = runtime.agent.rule_agent.mark_write_succeeded(
                            session
                        )

                        reply = completed.text

                    except Exception:

                        session.state = transition(
                            session.state,
                            Event.HUMAN_TAKEOVER
                        )

                        conversation.owner_mode = "HUMAN"

                        reply = (
                            "We could not safely confirm the delivery "
                            "update. Our support team will review it."
                        )

                elif result.response.intent == "HUMAN_HANDOFF":

                    conversation.owner_mode = "HUMAN"

            if reply:

                persist_message(
                    db,
                    conversation_id,
                    conversation.awb,
                    "OUTBOUND",
                    reply,
                    session.language
                )

        save_session(
            db,
            conversation,
            session
        )

        db.commit()

        return {
            "messages": (
                [{"text": reply}]
                if reply
                else []
            )
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to process customer message"
        )

    finally:

        await runtime.close()
