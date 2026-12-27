
from scripts.profile_dataset import (
    load_jsonl,
    profile_ndr,
    profile_conversations
)

def test_ndr_dataset_integrity():

    events = load_jsonl("ndr_events.jsonl")

    assert len(events) == 2000

    assert len({
        x["awb"] for x in events
    }) == 2000

    assert len({
        x["ndr_id"] for x in events
    }) == 2000

def test_ndr_reason_distribution():

    events = load_jsonl("ndr_events.jsonl")

    report = profile_ndr(events)

    assert report["reasons"]["CUSTOMER_NOT_REACHABLE"] == 757

    assert report["reasons"]["ADDRESS_ISSUE"] == 462

    assert sum(report["reasons"].values()) == 2000

def test_conversation_dataset_integrity():

    data = load_jsonl(
        "sample_conversations.jsonl"
    )

    assert len(data) == 300

    assert len({
        x["conversation_id"] for x in data
    }) == 300

def test_gold_outcome_distribution():

    data = load_jsonl(
        "sample_conversations.jsonl"
    )

    report = profile_conversations(data)

    assert report["outcomes"]["reattempt"] == 97

    assert report["outcomes"]["address_update"] == 55

    assert report["outcomes"]["opt_out"] == 15

def test_empty_conversations():

    data = load_jsonl(
        "sample_conversations.jsonl"
    )

    report = profile_conversations(data)

    assert report["empty_conversations"] == 21

def test_pincode_rejection_cases():

    data = load_jsonl(
        "sample_conversations.jsonl"
    )

    report = profile_conversations(data)

    assert report["pincode_rejection_cases"] == 11

def test_language_distribution():

    data = load_jsonl(
        "sample_conversations.jsonl"
    )

    report = profile_conversations(data)

    assert report["languages"] == {
        "en": 94,
        "hinglish": 88,
        "hi": 69,
        "ta": 49
    }