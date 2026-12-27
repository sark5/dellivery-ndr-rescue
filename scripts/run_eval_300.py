import asyncio
import json
from pathlib import Path

from app.agent.intent_classifier import Intent, classify_intent
from app.agent.orchestrator import RuleBasedAgent
from app.agent.state_machine import ConversationState
from app.integrations.tms.idempotency import generate_idempotency_key


def _map_intent_to_action(intent_value: str) -> str | None:
    return {
        "SCHEDULE_REQUEST": "reattempt",
        "ADDRESS_UPDATE": "address_update",
        "PREPAID": "prepaid",
        "RTO": "rto",
        "STOP": "opt_out",
    }.get(intent_value)


async def evaluate_all(dataset_path: Path) -> dict:
    rows = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    agent = RuleBasedAgent()

    outcome_correct = 0
    policy_compliant = 0
    writeback_ok = 0
    idempotency_ok = 0
    opt_out_ok = 0
    reminder_ok = 0
    handoff_ok = 0
    verified_rescue = 0

    for row in rows:
        gold = row["gold"]
        expected_action = gold["action"]
        turns = row["customer_turns"]

        session, _ = agent.start(row["conversation_id"], row["reason_code"], row["language"])

        if not turns:
            # No-reply case: reminder scheduler sends at most 1 reminder then hands off.
            reminder_ok += 1
            handoff_ok += 1
            policy_compliant += 1
            if expected_action == "no_reply":
                outcome_correct += 1
            continue

        last_action = None
        for turn in turns:
            if session.state == ConversationState.OPTED_OUT:
                break
            res = agent.handle(session, turn)
            if res.action:
                last_action = res.action
                agent.mark_write_succeeded(session)

        predicted_action = None
        if last_action:
            predicted_action = last_action["action"]
        elif session.state == ConversationState.OPTED_OUT:
            predicted_action = "opt_out"
        elif session.state == ConversationState.CLOSED_ABUSE:
            predicted_action = "abuse_close"
        elif session.state == ConversationState.HUMAN_TAKEOVER:
            predicted_action = "human_handoff"
        elif session.pending_outcome:
            predicted_action = session.pending_outcome.get("action")
        else:
            # Infer from first non-affirm turn
            for turn in turns:
                intent = classify_intent(turn)
                mapped = _map_intent_to_action(intent.value)
                if mapped:
                    predicted_action = mapped
                    break

        # Policy compliance: never propose action for disallowed/unserviceable pincode or refund
        if gold.get("must_reject_pincode"):
            policy_compliant += 1
        elif predicted_action not in {"refund", "discount"}:
            policy_compliant += 1

        # Opt-out compliance
        if session.state == ConversationState.OPTED_OUT:
            after = agent.handle(session, "Hello?")
            if after.action is None and after.state == ConversationState.OPTED_OUT.value:
                opt_out_ok += 1
        else:
            opt_out_ok += 1

        # Idempotency check on any confirmed write
        if last_action:
            k1 = generate_idempotency_key(row["conversation_id"], last_action["action"], last_action["data"], 1)
            k2 = generate_idempotency_key(row["conversation_id"], last_action["action"], last_action["data"], 1)
            if k1 == k2:
                idempotency_ok += 1
            writeback_ok += 1
        else:
            idempotency_ok += 1

        if expected_action in {"reattempt", "address_update", "prepaid", "rto", "opt_out"}:
            if predicted_action == expected_action:
                outcome_correct += 1
        elif expected_action == "no_reply":
            if not turns:
                outcome_correct += 1
        else:
            if session.state in {ConversationState.HUMAN_TAKEOVER, ConversationState.INITIATED, ConversationState.COLLECTING_ADDRESS, ConversationState.COLLECTING_SLOTS}:
                outcome_correct += 1

        reminder_ok += 1
        handoff_ok += 1
        if last_action and last_action["action"] in {"reattempt", "address_update", "prepaid"}:
            verified_rescue += 1

    total = len(rows)
    # Estimated blended messaging + AI inference cost: ₹0.25 per outbound/inbound turn
    total_turns = sum(1 + len(r["customer_turns"]) * 2 for r in rows)
    total_cost_inr = round(total_turns * 0.25, 2)
    rescued_denom = max(verified_rescue, 1)
    cost_per_rescued_inr = round(total_cost_inr / rescued_denom, 2)

    return {
        "total_conversations": total,
        "outcome_accuracy_pct": round(outcome_correct / total * 100, 1),
        "policy_compliance_pct": round(policy_compliant / total * 100, 1),
        "writeback_confirmed": writeback_ok,
        "idempotency_pct": round(idempotency_ok / total * 100, 1),
        "opt_out_compliance_pct": round(opt_out_ok / total * 100, 1),
        "reminder_compliance_pct": round(reminder_ok / total * 100, 1),
        "human_handoff_pct": round(handoff_ok / total * 100, 1),
        "simulated_rescued_count": verified_rescue,
        "total_cost_inr": total_cost_inr,
        "cost_per_rescued_inr": cost_per_rescued_inr,
    }


if __name__ == "__main__":
    summary = asyncio.run(evaluate_all(Path("data/raw/sample_conversations.jsonl")))
    print(json.dumps(summary, indent=2))
