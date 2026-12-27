
from cryptography.fernet import Fernet

from app.core.config import settings

from app.agent.orchestrator import RuleBasedAgent

from app.agent.session_persistence import (
    encrypt_session,
    restore_session
)

def test_session_encryption_roundtrip(monkeypatch):

    monkeypatch.setattr(
        settings,
        "outbox_encryption_key",
        Fernet.generate_key().decode()
    )

    agent = RuleBasedAgent()

    session, _ = agent.start(
        "TEST-AWB-001",
        "CUSTOMER_NOT_REACHABLE",
        "en"
    )

    session.slot_draft = {
        "date_expression": "2026-12-28",
        "slot": "morning"
    }

    ciphertext = encrypt_session(session)

    restored = restore_session(ciphertext)

    assert restored.awb == session.awb

    assert restored.state == session.state

    assert restored.slot_draft == session.slot_draft

def test_pending_address_is_encrypted(monkeypatch):

    monkeypatch.setattr(
        settings,
        "outbox_encryption_key",
        Fernet.generate_key().decode()
    )

    agent = RuleBasedAgent()

    session, _ = agent.start(
        "TEST-AWB-002",
        "ADDRESS_ISSUE",
        "en"
    )

    session.address_draft = {
        "line1": "Plot 12 Main Road",
        "landmark": "Central Market",
        "city": "Bhubaneswar",
        "pincode": "751001"
    }

    ciphertext = encrypt_session(session)

    assert "Plot 12" not in ciphertext

    restored = restore_session(ciphertext)

    assert restored.address_draft["line1"] == "Plot 12 Main Road"