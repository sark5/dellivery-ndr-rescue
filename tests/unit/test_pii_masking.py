from app.core.pii_masking import mask_pii


def test_phone_masked():

    result = mask_pii("Call me at 9876543210")

    assert "9876543210" not in result
    assert "[PHONE_MASKED]" in result


def test_email_masked():

    result = mask_pii("My email is test@example.com")

    assert "test@example.com" not in result


def test_known_name_masked():

    result = mask_pii(
        "Rahul needs delivery",
        known_names=["Rahul"]
    )

    assert "Rahul" not in result


def test_address_message_redacted():

    result = mask_pii(
        "Deliver to Plot 12 Main Road"
    )

    assert "Plot 12" not in result


def test_pincode_preserved():

    result = mask_pii("My pincode is 751001")

    assert "751001" in result