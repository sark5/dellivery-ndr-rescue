# TMS Integration Documentation

## Connection
Base URL:
https://d2fx6o52qv8n2b.cloudfront.net

Authentication:
Authorization: Bearer <API_KEY>

## NDR listing
GET /v1/ndr

Query:
- status
- page
- per_page

Pagination:
- Record array field: [FILL FROM OBSERVED RESPONSE]
- Next page field: next_page

## Shipment lookup
GET /v1/shipments/{awb}

Observed response fields:
[FILL FROM ACTUAL RESPONSE]

## Pincode validation
GET /v1/pincodes/{pincode}

Observed response fields:
[FILL FROM ACTUAL RESPONSE]

## Reliability
- Maximum 30 requests/minute.
- Target rate: 27 requests/minute.
- Retry transient failures with bounded backoff.
- Respect Retry-After.
- Do not retry unkeyed POST requests.
- Reconcile ambiguous writes using shipment lookup.
- Use deterministic Idempotency-Key values.

## Verification
Record:
- Date of test
- Tenant test identifier (not API key)
- Tested endpoints
- HTTP status codes
- Pagination results
- Failure recovery results

Never store API keys or customer PII in this document.