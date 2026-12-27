import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.encryption import encrypt_json
from app.db.database import Base, get_db
from app.db.models import (
    Brand,
    BrandConfig,
    Conversation,
    CustomerSession,
    NDR,
    OutboundWrite,
    Reminder,
    Shipment,
    ShipmentEvent,
)
from app.integrations.tms.errors import TMSConnectionError
from app.main import app
from app.workers.outbox_recovery import recover_pending_writes
from app.workers.reminder_scheduler import process_due_reminders
from app.workers.voice_fallback import trigger_voice_fallbacks


@pytest.fixture()
def db_session(monkeypatch):
    monkeypatch.setattr(settings, "outbox_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "ops_api_token", "test-ops-secret")
    monkeypatch.setattr(settings, "tms_webhook_secret", "")

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = SessionLocal()

    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    yield session
    app.dependency_overrides.clear()
    session.close()
    Base.metadata.drop_all(bind=engine)


def test_ops_auth_and_metrics_separate_verified_rescues(db_session):
    client = TestClient(app)

    unauth = client.get("/api/ops/metrics")
    assert unauth.status_code == 401

    db_session.add(Shipment(awb="AWB-1", status="NDR_OPEN"))
    db_session.add(Shipment(awb="AWB-2", status="DELIVERED"))
    db_session.add(NDR(awb="AWB-1", ndr_id="N1", reason_code="CUSTOMER_NOT_REACHABLE", status="open"))
    db_session.add(NDR(awb="AWB-2", ndr_id="N2", reason_code="CUSTOMER_NOT_REACHABLE", status="closed"))
    db_session.add(
        ShipmentEvent(awb="AWB-1", event_type="tms.write_succeeded", actor="system", payload_masked={})
    )
    db_session.commit()

    resp = client.get("/api/ops/metrics", headers={"X-Ops-Token": "test-ops-secret"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_ndrs"] == 2
    assert data["reattempts_proposed"] == 1
    assert data["verified_rescued"] == 1
    assert data["rescued_pct"] == 50.0
    assert "avg_time_to_resolve_minutes" in data


def test_ops_takeover_release_and_human_reply(db_session):
    client = TestClient(app)
    db_session.add(Shipment(awb="AWB-10", status="NDR_OPEN"))
    db_session.add(Conversation(id="conv-10", awb="AWB-10", state="INITIATED", owner_mode="AI"))
    db_session.commit()

    headers = {"X-Ops-Token": "test-ops-secret"}

    # Cannot send human reply before takeover
    r_before = client.post("/api/ops/conversations/conv-10/messages", headers=headers, json={"text": "Hi"})
    assert r_before.status_code == 409

    # Atomic takeover
    r_take = client.post("/api/ops/conversations/conv-10/takeover", headers=headers, json={"agent_id": "ops-1"})
    assert r_take.status_code == 200
    assert r_take.json()["owner_mode"] == "HUMAN"

    # Second takeover conflicts
    r_dup = client.post("/api/ops/conversations/conv-10/takeover", headers=headers, json={"agent_id": "ops-2"})
    assert r_dup.status_code == 409

    # Human reply succeeds
    r_msg = client.post("/api/ops/conversations/conv-10/messages", headers=headers, json={"text": "We will call you."})
    assert r_msg.status_code == 200

    # Release back to AI
    r_rel = client.post("/api/ops/conversations/conv-10/release", headers=headers, json={})
    assert r_rel.status_code == 200
    assert r_rel.json()["owner_mode"] == "AI"


def test_customer_session_token_auth_and_polling(db_session):
    client = TestClient(app)
    db_session.add(Shipment(awb="AWB-20", status="NDR_OPEN"))
    db_session.add(Conversation(id="conv-20", awb="AWB-20", state="INITIATED", owner_mode="HUMAN"))
    raw_token = "secret-customer-token-xyz"
    db_session.add(
        CustomerSession(
            conversation_id="conv-20",
            token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
    )
    db_session.commit()

    # Missing token rejected
    assert client.get("/api/chat/conversations/conv-20/messages").status_code == 401
    # Wrong token rejected
    assert (
        client.get(
            "/api/chat/conversations/conv-20/messages",
            headers={"X-Customer-Token": "wrong"},
        ).status_code
        == 401
    )

    # Human ops posts a reply
    client.post(
        "/api/ops/conversations/conv-20/messages",
        headers={"X-Ops-Token": "test-ops-secret"},
        json={"text": "Hello from ops"},
    )

    # Customer polls with valid token and sees human reply
    poll = client.get(
        "/api/chat/conversations/conv-20/messages",
        headers={"X-Customer-Token": raw_token},
    )
    assert poll.status_code == 200
    assert len(poll.json()["messages"]) == 1
    assert poll.json()["messages"][0]["text"] == "Hello from ops"


def test_webhook_ingests_ndr_and_delivery(db_session):
    client = TestClient(app)
    r1 = client.post(
        "/api/webhooks/tms",
        json={
            "event_type": "ndr.opened",
            "awb": "AWB-30",
            "ndr_id": "NDR-30",
            "reason_code": "ADDRESS_ISSUE",
            "attempt_no": 1,
        },
    )
    assert r1.status_code == 200
    assert db_session.get(Shipment, "AWB-30").status == "NDR_OPEN"

    r2 = client.post(
        "/api/webhooks/tms",
        json={"event_type": "shipment.delivered", "awb": "AWB-30", "ndr_id": "NDR-30"},
    )
    assert r2.status_code == 200
    assert db_session.get(Shipment, "AWB-30").status == "DELIVERED"


@pytest.mark.asyncio
async def test_outbox_recovery_reconciles_processing_without_blind_retry(db_session):
    db_session.add(Shipment(awb="AWB-40", status="NDR_OPEN"))
    db_session.add(Conversation(id="conv-40", awb="AWB-40", state="WRITING_TMS", owner_mode="AI"))
    db_session.add(
        OutboundWrite(
            awb="AWB-40",
            action_type="prepaid",
            confirmation_version=1,
            idempotency_key="key-40",
            payload_ciphertext=encrypt_json({"mode": "prepaid"}),
            payload_masked={"action": "prepaid"},
            status="PROCESSING",
            attempts=1,
        )
    )
    db_session.commit()

    calls = []

    class FakeTMS:
        async def request(self, method, path, **kwargs):
            calls.append((method, path))
            if method == "GET":
                return {"awb": "AWB-40", "payment_mode": "prepaid"}
            raise AssertionError("Must not blind-retry POST for PROCESSING")

    summary = await recover_pending_writes(db_session, FakeTMS())
    assert summary.reconciled == 1
    assert calls == [("GET", "/v1/shipments/AWB-40")]
    record = db_session.scalar(select(OutboundWrite).where(OutboundWrite.awb == "AWB-40"))
    assert record.status == "RECONCILED"


@pytest.mark.asyncio
async def test_outbox_recovery_escalates_unresolved_processing(db_session):
    db_session.add(Shipment(awb="AWB-41", status="NDR_OPEN"))
    db_session.add(Conversation(id="conv-41", awb="AWB-41", state="WRITING_TMS", owner_mode="AI"))
    db_session.add(
        OutboundWrite(
            awb="AWB-41",
            action_type="prepaid",
            confirmation_version=1,
            idempotency_key="key-41",
            payload_ciphertext=encrypt_json({"mode": "prepaid"}),
            payload_masked={"action": "prepaid"},
            status="PROCESSING",
            attempts=1,
        )
    )
    db_session.commit()

    class FailingTMS:
        async def request(self, method, path, **kwargs):
            raise TMSConnectionError("timeout")

    summary = await recover_pending_writes(db_session, FailingTMS())
    assert summary.escalated == 1
    assert db_session.get(Conversation, "conv-41").owner_mode == "HUMAN"


def test_reminder_scheduler_sends_at_most_one_reminder(db_session):
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    old = now - timedelta(hours=4)

    db_session.add(Shipment(awb="AWB-50", status="NDR_OPEN"))
    db_session.add(Shipment(awb="AWB-51", status="NDR_OPEN"))
    db_session.add(Shipment(awb="AWB-52", status="NDR_OPEN"))
    db_session.add(
        Conversation(id="c-elig", awb="AWB-50", state="INITIATED", owner_mode="AI", last_message_at=old)
    )
    db_session.add(
        Conversation(
            id="c-optout", awb="AWB-51", state="INITIATED", owner_mode="AI", opted_out=True, last_message_at=old
        )
    )
    db_session.add(
        Conversation(id="c-human", awb="AWB-52", state="INITIATED", owner_mode="HUMAN", last_message_at=old)
    )
    db_session.commit()

    first = process_due_reminders(db_session, now=now)
    second = process_due_reminders(db_session, now=now + timedelta(hours=1))
    assert first == 1
    assert second == 0
    assert len(list(db_session.scalars(select(Reminder)).all())) == 1


@pytest.mark.asyncio
async def test_voice_fallback_triggers_once_when_brand_enabled(db_session):
    now = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)
    old = now - timedelta(hours=3)

    db_session.add(Brand(id="brand-v", name="VoiceBrand"))
    db_session.add(BrandConfig(brand_id="brand-v", voice_fallback_enabled=True))
    db_session.add(Shipment(awb="AWB-60", brand_id="brand-v", status="NDR_OPEN"))
    db_session.add(
        Conversation(
            id="c-voice",
            awb="AWB-60",
            brand_id="brand-v",
            state="INITIATED",
            owner_mode="AI",
            reminder_sent=True,
            last_message_at=old,
        )
    )
    db_session.commit()

    called = []

    class FakeVoice:
        async def place_call(self, awb, language):
            called.append((awb, language))

    first = await trigger_voice_fallbacks(db_session, voice_client=FakeVoice(), now=now)
    second = await trigger_voice_fallbacks(db_session, voice_client=FakeVoice(), now=now + timedelta(hours=1))
    assert first == 1
    assert second == 0
    assert called == [("AWB-60", "en")]


def test_multiturn_hinglish_schedule_and_dmy_date():
    from app.agent.orchestrator import RuleBasedAgent
    from app.agent.state_machine import ConversationState

    agent = RuleBasedAgent()
    session, _ = agent.start("AWB-HINGLISH", "CUSTOMER_NOT_REACHABLE", "en")

    r1 = agent.handle(session, "dekho mujhe kal kam he,parso deliver kar do")
    assert session.language == "hinglish"
    assert session.state == ConversationState.COLLECTING_SLOTS
    assert "slot" in r1.text.lower()

    r2 = agent.handle(session, "afternoon")
    assert session.state == ConversationState.AWAITING_CONFIRMATION
    assert "afternoon" in r2.text

    session2, _ = agent.start("AWB-DMY", "CUSTOMER_NOT_REACHABLE", "en")
    r3 = agent.handle(session2, "29-12-26,afternoon")
    assert session2.state == ConversationState.AWAITING_CONFIRMATION
    assert "2026-12-29" in r3.text

    # Confirm and then change mind after RESOLVED with typo + multiple dates
    r4 = agent.handle(session2, "yes")
    assert r4.action["action"] == "reattempt"
    agent.mark_write_succeeded(session2)
    assert session2.state == ConversationState.RESOLVED

    r5 = agent.handle(
        session2,
        "no actaully i forget that,i have an meeting on 29-12-2026,can you reschedule to tommorw morning",
    )
    assert session2.state == ConversationState.AWAITING_CONFIRMATION
    assert "tomorrow" in r5.text
    assert "morning" in r5.text


@pytest.mark.asyncio
async def test_real_world_questions_answered_via_rag_without_llm():
    from pathlib import Path
    from app.agent.hybrid_orchestrator import HybridConversationAgent
    from app.agent.llm.fallback import HybridInterpreter
    from app.agent.orchestrator import RuleBasedAgent
    from app.agent.rag.retriever import KnowledgeRetriever

    retriever = KnowledgeRetriever(Path("app/agent/knowledge"))
    service = HybridConversationAgent(
        RuleBasedAgent(),
        HybridInterpreter(llm_client=None, retriever=retriever),
    )
    session, _ = service.rule_agent.start("AWB-FAQ", "CUSTOMER_NOT_REACHABLE", "en")

    res = await service.handle(session, "Can my neighbor or security guard receive the parcel?")
    assert res.source == "rag_fallback"
    assert res.response.intent == "DELIVERY_ANSWER"
    assert "neighbor" in res.response.text.lower() or "security guard" in res.response.text.lower()
