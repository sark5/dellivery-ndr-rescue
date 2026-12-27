# Dellivery NDR Rescue Database Design

## Database Technology

- SQLAlchemy 2.0
- SQLite development database
- PostgreSQL-compatible schema
- Alembic migrations

## Tables

### brands
Stores D2C brand information.

### brand_configs
Stores language preferences, allowed actions,
tone and reminder configuration.

### shipments
Stores shipment identification and operational status.

### ndrs
Stores failed delivery events.

Unique constraint:
(awb, ndr_id)

### conversations
Stores conversation state and ownership.

### messages
Stores masked customer and agent messages.

### shipment_events
Stores append-only operational events.

### outbound_writes
Stores pending and completed TMS write operations.

Unique constraints:
- idempotency_key
- (awb, action_type, confirmation_version)

## Security

- Do not store raw API credentials.
- Mask customer information in logs.
- Store only masked message content.
- Encrypt sensitive outbox payloads before persistence.
- Restrict database access.
- Avoid deleting shipment audit records.

## Transactions

Related database operations should be committed
together.

TMS network calls must not be performed while
holding long-running database transactions.

## Migrations

Alembic manages schema changes.

Initial migration:
create NDR rescue schema.