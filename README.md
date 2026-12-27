# Dellivery NDR Rescue

Hybrid AI + deterministic Non-Delivery Report (NDR) rescue platform built with **FastAPI**, **SQLAlchemy + Alembic**, and **React (Vite)**.

## Architecture

1. **Ingestion (`POST /api/webhooks/tms` + `app/workers/ndr_poller.py`)**: Receives TMS NDR webhooks and polls missed open NDRs idempotently.
2. **Hybrid Conversation Agent (`app/agent/`)**: Deterministic state machine + rule engine (`orchestrator.py`) combined with PII-masked LLM + brand-isolated RAG fallback (`hybrid_orchestrator.py`), policy validation (`policy/validator.py`), and reply guardrails (`policy/action_guard.py`). Supports `en`, `hi` (Devanagari), `hinglish`, and `ta` (Tamil).
3. **Secure Customer Channel (`app/api/routes/customer_chat.py` + `frontend/src/pages/CustomerChat.jsx`)**: Issues per-session random tokens (SHA-256 hashed in DB, stored in `sessionStorage`), polls for AI and human ops replies, and revokes tokens on terminal states.
4. **Durable TMS Write-back & Outbox Recovery (`app/services/writeback_service.py` + `app/workers/outbox_recovery.py`)**: Rate-limited, retrying TMS client with idempotency keys, pincode serviceability checks, encrypted outbox payloads, read-after-timeout reconciliation, and human escalation.
5. **Operations Console (`app/api/routes/ops.py` + `frontend/src/pages/OpsDashboard.jsx`)**: Filtered NDR queue, conversation transcript + shipment timeline, atomic human takeover/release, human replies, and verified rescue / time-to-resolve metrics.
6. **Reminder & Voice Fallback Workers (`app/workers/reminder_scheduler.py`, `app/workers/voice_fallback.py`)**: Persistent single-reminder enforcement and brand-configurable outbound voice fallback.

## Setup & Running Locally

### Backend
```powershell
.\venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --workers 1
```

Key environment variables (`.env`):
- `DATABASE_URL` (defaults to `sqlite:///./ndr_rescue.db`)
- `OUTBOX_ENCRYPTION_KEY` (Fernet key for encrypting session state, credentials, and outbox payloads)
- `OPS_API_TOKEN` (token for `X-Ops-Token` on `/api/ops/*`)
- `TMS_BASE_URL`, `TMS_API_KEY`, `TMS_NDR_RECORDS_FIELD`, `TMS_PINCODE_SERVICEABLE_FIELD`
- `LLM_ENABLED`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

## Verification

- **Unit tests**: `.\venv\Scripts\pytest tests/unit/ -v`
- **300-conversation evaluation**: `.\venv\Scripts\python -m scripts.run_eval_300`
- **Frontend production build**: `cd frontend && npm run build`
