
from app.agent.policy.action_guard import (
    validate_llm_reply,
    contains_unauthorized_promise,
    contains_sensitive_information
)


def test_safe_reply():

    assert validate_llm_reply(
        "Your delivery request is being reviewed."
    )


def test_refund_promise_rejected():

    assert not validate_llm_reply(
        "We will refund your money."
    )


def test_discount_promise_rejected():

    assert contains_unauthorized_promise(
        "You will receive 20% discount."
    )


def test_phone_number_rejected():

    assert contains_sensitive_information(
        "Call 9876543210 for assistance."
    )


def test_email_rejected():

    assert not validate_llm_reply(
        "Contact us at customer@example.com"
    )


def test_long_response_rejected():

    assert not validate_llm_reply(
        "A" * 701
    )


def test_empty_response_rejected():

    assert not validate_llm_reply("")
