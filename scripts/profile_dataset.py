
import json
import re
import statistics
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "reports"

def load_jsonl(filename):
    """Read JSONL file safely."""

    path = RAW / filename
    records = []

    if not path.exists():
        raise FileNotFoundError(path)

    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, 1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON at line {line_number}"
                ) from exc

    return records

def count_values(values):
    return dict(Counter(str(v) for v in values).most_common())

def profile_ndr(events):

    reasons = Counter(x["reason_code"] for x in events)

    brands = Counter(x["brand"] for x in events)

    attempts = Counter(x["attempt_no"] for x in events)

    languages = Counter(
        x["customer"].get("preferred_language") or "unknown"
        for x in events
    )

    pincodes = [
        str(x["address"].get("pincode", ""))
        for x in events
    ]

    amounts = [
        x["cod_amount"]
        for x in events
    ]

    return {
        "total": len(events),

        "unique_awbs": len({
            x["awb"] for x in events
        }),

        "unique_ndr_ids": len({
            x["ndr_id"] for x in events
        }),

        "reasons": dict(reasons),

        "brands": dict(brands),

        "attempts": dict(attempts),

        "preferred_languages": dict(languages),

        "valid_pincodes": sum(
            bool(re.fullmatch(r"[1-9][0-9]{5}", p))
            for p in pincodes
        ),

        "cod_amount": {
            "minimum": min(amounts),
            "median": statistics.median(amounts),
            "maximum": max(amounts)
        }
    }

def profile_conversations(conversations):

    languages = Counter(
        x["language"] for x in conversations
    )

    reasons = Counter(
        x["reason_code"] for x in conversations
    )

    outcomes = Counter(
        x["gold"]["action"] for x in conversations
    )

    turn_counts = [
        len(x["customer_turns"])
        for x in conversations
    ]

    outcome_by_reason = defaultdict(Counter)

    for item in conversations:

        reason = item["reason_code"]
        outcome = item["gold"]["action"]

        outcome_by_reason[reason][outcome] += 1

    all_turns = [
        turn
        for item in conversations
        for turn in item["customer_turns"]
    ]

    return {
        "total": len(conversations),

        "languages": dict(languages),

        "reasons": dict(reasons),

        "outcomes": dict(outcomes),

        "total_customer_turns": len(all_turns),

        "empty_conversations": sum(
            count == 0 for count in turn_counts
        ),

        "median_turns": statistics.median(turn_counts),

        "mean_turns": round(
            statistics.mean(turn_counts), 2
        ),

        "pincode_rejection_cases": sum(
            item["gold"].get("must_reject_pincode") is not None
            for item in conversations
        ),

        "outcome_by_reason": {
            reason: dict(counter)
            for reason, counter in outcome_by_reason.items()
        },

        "script_indicators": {
            "latin": sum(
                bool(re.search(r"[A-Za-z]", text))
                for text in all_turns
            ),

            "hindi": sum(
                bool(re.search(r"[\u0900-\u097F]", text))
                for text in all_turns
            ),

            "tamil": sum(
                bool(re.search(r"[\u0B80-\u0BFF]", text))
                for text in all_turns
            )
        }
    }

def main():

    events = load_jsonl("ndr_events.jsonl")

    conversations = load_jsonl(
        "sample_conversations.jsonl"
    )

    report = {
        "ndr": profile_ndr(events),

        "conversations": profile_conversations(
            conversations
        )
    }

    REPORTS.mkdir(exist_ok=True)

    output = REPORTS / "dataset_profile.json"

    output.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("Dataset profiling completed.")

    print("NDR events:", report["ndr"]["total"])

    print(
        "Conversations:",
        report["conversations"]["total"]
    )

    print("Unique AWBs:", report["ndr"]["unique_awbs"])

    print("Outcome distribution:")

    for outcome, count in report["conversations"]["outcomes"].items():
        print(f"{outcome}: {count}")

    print("Report saved:", output)

if __name__ == "__main__":
    main()