
# Dellivery NDR Rescue — Discovery Note

## 1. Problem

Dellivery handles failed COD deliveries through a
40-person NDR operations desk in Gurugram.

Current workflow relies on manual calls from spreadsheets.
The team reaches approximately 35% of customers, often
after the shipment has already been marked for return.

Each RTO costs the brand approximately ₹150–₹200.

The pilot aims to automate customer communication,
resolve delivery problems and update the TMS.

## 2. Users

1. Customers receiving COD shipments.
2. NDR operations agents.
3. Operations Head and hub managers.
4. D2C brand partners.

## 3. Existing Workflow

1. Courier attempts a delivery.
2. Delivery fails and an NDR is generated.
3. NDR enters the operations workflow.
4. An agent manually calls the customer.
5. The agent tries to resolve the issue.
6. The delivery outcome is updated in the TMS.

## 4. Proposed Workflow

1. Receive an NDR through webhook or polling.
2. Fetch shipment information from the TMS.
3. Initiate a customer chat.
4. Detect reason and customer language.
5. Collect a structured resolution.
6. Validate date, slot and pincode.
7. Ask customer to confirm.
8. Execute the correct TMS write.
9. Record the complete shipment timeline.
10. Escalate unresolved cases to human operations.

## 5. Pilot Dataset Findings

- NDR events: 2,000.
- Sample conversations: 300.
- Customer languages: English, Hindi, Hinglish and Tamil.
- Five main NDR failure categories.
- 21 sample conversations contain no replies.
- 11 sample cases require pincode rejection.

See reports/dataset_profile.json for detailed distributions.

## 6. Success Metrics

Business targets from the client brief:

- Reduce pilot-brand RTO from 31% to below 24%.
- Achieve reattempt success above 70%.
- Median time to resolution below two hours.
- Initiate chat within 30 minutes of failed delivery.

Additional pilot KPI:

- Cost per rescued shipment below ₹10,
  as requested during kickoff.

A confirmed customer reschedule is not automatically
a rescued shipment. Rescue should ultimately be measured
through successful delivery.

## 7. Scope

Included:

- TMS API integration.
- Multilingual customer conversation.
- Reason-specific conversation flows.
- Address and pincode validation.
- Delivery rescheduling.
- Prepaid conversion.
- RTO confirmation.
- Single reminder.
- STOP opt-out.
- Operations dashboard.
- Human takeover.
- Event timeline and evaluation.

## 8. Non-Scope

- Automatic refunds.
- Discounts or coupons.
- Unapproved delivery promises.
- Multiple reminder campaigns.
- Full production WhatsApp Business onboarding
  during the five-day pilot.

## 9. Risks

| Risk | Mitigation |
|---|---|
| TMS failures | Retries and backoff |
| Duplicate reschedule | Idempotency |
| Incorrect address | Pincode validation |
| Language mismatch | Per-message language detection |
| Customer opt-out | STOP enforcement |
| Privacy leakage | PII masking |
| Ambiguous reply | Ask again or human escalation |
| Wrong delivery date | IST validation |

## 10. Open Questions

1. What exact TMS response schemas are returned?
2. How is a successful address update represented?
3. Does the TMS provide delivery completion status?
4. How should the team assign human takeovers?
5. What defines a rescued shipment in the pilot dashboard?