# Dellivery NDR Rescue — System Architecture

## 1. High-Level Overview

Dellivery NDR Rescue is a hybrid AI + deterministic Non-Delivery Report (NDR) recovery platform. It ingests failed delivery events from a Transport Management System (TMS), conducts multilingual customer conversations, enforces policy and PII guardrails, writes confirmed outcomes back to the TMS idempotently, and provides an Operations Console for live human takeover and verified rescue tracking.

```mermaid
flowchart LR
    TMS["TMS (Webhooks & REST API)"] -->|"POST /api/webhooks/tms or ndr_poller"| API["FastAPI Backend"]
    Cust["Customer Chat (React / Vercel)"] -->|"POST/GET /api/chat/..."| API
    Ops["Operations Console (React / Vercel)"] -->|"GET/POST /api/ops/..."| API
    API --> Agent["Hybrid Conversation Agent"]
    Agent -->|"LLM_ENABLED=true"| LLM["LLM + RAG Retriever"]
    Agent -->|"Deterministic Rules & Guardrails"| Policy["Policy Validator & Action Guard"]
    API --> DB["SQLAlchemy DB (SQLite / PostgreSQL)"]
    API -->|"WritebackService"| TMS
    Workers["Background Workers"] --> DB
    Workers --> TMS
```

---

## 2. Core Layers & Modules

### A. API Layer (`app/api/routes/`)
- **Customer Channel (`app/api/routes/customer_chat.py`)**:
  - `POST /api/chat/conversations`: Validates open NDR via TMS, creates `Shipment`, `NDR`, `Conversation`, and `CustomerSession`, returning a cryptographically random `session_token` (only its SHA-256 `token_hash` is persisted).
  - `GET /api/chat/conversations/{id}/messages`: Authenticated polling endpoint (`X-Customer-Token` / `Bearer`) delivering AI and human ops replies to React.
  - `POST /api/chat/conversations/{id}/messages`: Processes customer turns, suppresses AI when `owner_mode == "HUMAN"`, and revokes session tokens on terminal states (`OPTED_OUT`, `CLOSED_ABUSE`, `CLOSED_RTO`, `EXPIRED_NO_REPLY`).
- **Operations Console (`app/api/routes/ops.py`)**:
  - Protected by `X-Ops-Token` (`OPS_API_TOKEN`).
  - `GET /api/ops/ndrs`: Paginated, filterable NDR queue (`awb`, `status`, `reason`, `language`, `owner_mode`).
  - `GET /api/ops/metrics`: Reports `total_ndrs`, `contacted`, `resolved`, `reattempts_proposed`, `verified_rescued` (only `Shipment.status == "DELIVERED"`), `rescued_pct`, and `avg_time_to_resolve_minutes`.
  - `GET /api/ops/conversations/{id}`: Full masked transcript + per-shipment event timeline.
  - `POST /api/ops/conversations/{id}/takeover` & `/release`: Atomic DB-level ownership transitions (`AI` ↔ `HUMAN`).
  - `POST /api/ops/conversations/{id}/messages`: Records human ops replies when `owner_mode == "HUMAN"`.
- **Webhooks (`app/api/routes/webhooks.py`)**:
  - `POST /api/webhooks/tms`: Ingests `ndr.opened`, `shipment.delivered`, and `shipment.rto` events into `Shipment`, `NDR`, and `ShipmentEvent`.
- **Evaluation (`app/api/routes/eval.py`) & Health (`app/api/routes/health.py`)**:
  - Fixed-contract `/api/eval/...` endpoints and `/api/health`, `/api/health/database`.

### B. Hybrid Conversation Agent (`app/agent/`)
- **State Machine (`state_machine.py`)**: Governs `ConversationState` (`INITIATED`, `COLLECTING_SLOTS`, `COLLECTING_ADDRESS`, `AWAITING_CONFIRMATION`, `WRITING_TMS`, `RESOLVED`, `CLOSED_RTO`, `OPTED_OUT`, `CLOSED_ABUSE`, `HUMAN_TAKEOVER`, `EXPIRED_NO_REPLY`). Allows post-`RESOLVED` customer modifications while keeping `OPTED_OUT`, `CLOSED_ABUSE`, `CLOSED_RTO`, and `EXPIRED_NO_REPLY` strictly terminal.
- **Deterministic Orchestrator (`orchestrator.py`)**: `RuleBasedAgent` handles reason- and language-specific greetings (`en`, `hi`, `hinglish`, `ta`), multi-turn `slot_draft` and `address_draft` collection, explicit `YES/NO` confirmation, `STOP` opt-outs, and abuse closure.
- **Hybrid + RAG Orchestrator (`hybrid_orchestrator.py`)**: `HybridConversationAgent` combines `RuleBasedAgent`, `HybridInterpreter` (`app/agent/llm/fallback.py`), and `KnowledgeRetriever` (`app/agent/rag/retriever.py`, BM25 over `app/agent/knowledge/`).
- **Safety & Policy (`app/agent/policy/`, `app/core/pii_masking.py`)**:
  - Masks phone numbers, emails, names, and addresses before LLM calls and message/event logs.
  - `validate_interpretation()` enforces brand `allowed_actions`, delivery date windows (today through +3 days, excluding Sundays), and clarification flags.
  - `validate_llm_reply()` blocks unauthorized refund/discount promises and PII leaks.

### C. TMS Integration & Write-back (`app/integrations/tms/`, `app/services/writeback_service.py`)
- **`TMSClient`**: Async `httpx` client with Bearer auth, exponential backoff retries (`retry.py`), and token-bucket rate limiting (`rate_limiter.py`).
- **Pagination (`pagination.py`)**: Loop-safe multi-page NDR fetching.
- **Idempotent Write-back (`writeback_service.py`)**:
  - Validates payloads (including live `/v1/pincodes/{pincode}` serviceability checks for `address_update`).
  - Generates deterministic idempotency keys (`awb`, `action_type`, payload, `confirmation_version`).
  - Persists encrypted `OutboundWrite` intent before network IO; reconciles ambiguous failures (`GET /v1/shipments/{awb}`) before marking `RECONCILIATION_REQUIRED`.

### D. Background Workers (`app/workers/`)
- **`outbox_recovery.py`**: Recovers `PENDING` and `PROCESSING` writes; reconciles `PROCESSING` via `GET` before ever retrying, and escalates unverified writes to `HUMAN`.
- **`reminder_scheduler.py`**: Enforces at most one reminder per conversation via a unique `Reminder` record, skipping opted-out, terminal, and human-owned conversations.
- **`ndr_poller.py`**: Polls `NDRService.get_open_ndrs()` to recover missed webhook events.
- **`voice_fallback.py`**: Triggers brand-enabled outbound voice fallback calls after an unanswered reminder.

---

## 3. Data Model (`app/db/models.py` & `migrations/`)

```mermaid
erDiagram
    Brand ||--o| BrandConfig : has
    Brand ||--o{ Shipment : owns
    Shipment ||--o{ NDR : records
    Shipment ||--o{ Conversation : tracks
    Shipment ||--o{ ShipmentEvent : logs
    Shipment ||--o{ OutboundWrite : queues
    Conversation ||--o{ Message : contains
    Conversation ||--o{ CustomerSession : authenticates
    Conversation ||--o| Reminder : schedules
```

Sensitive fields (`agent_state_ciphertext`, `tms_api_key_ciphertext`, `OutboundWrite.payload_ciphertext`) are encrypted at rest with Fernet (`OUTBOX_ENCRYPTION_KEY`), and `CustomerSession.token_hash` stores only a SHA-256 hash.

---

## 4. Frontend & Deployment Architecture

- **Frontend (`frontend/`)**: React 19 + Vite + React Router (`CustomerChat.jsx`, `OpsDashboard.jsx`), deployed on **Vercel** with `frontend/vercel.json` SPA rewrites and `VITE_API_BASE_URL` pointing to the backend.
- **Backend (`app/main.py`)**: FastAPI + Uvicorn with `CORSMiddleware` and Alembic migrations (`alembic upgrade head`), deployed on **Render** backed by PostgreSQL (or SQLite for local development).
