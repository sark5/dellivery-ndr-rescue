import re


PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)"
)

EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

UPI_PATTERN = re.compile(
    r"\b[A-Za-z0-9._-]+@(?:okaxis|okhdfcbank|ybl|paytm)\b",
    re.IGNORECASE
)

AWB_PATTERN = re.compile(
    r"\b[A-Z]{2,5}\d{7,15}\b"
)

ADDRESS_PATTERN = re.compile(
    r"(?im)^\s*(address|line1|landmark|house|street|city)\s*[:=].*$"
)

ADDRESS_HINT = re.compile(
    r"\b(?:plot|flat|house no|street address|my address|"
    r"near my house|deliver to|landmark)\b",
    re.IGNORECASE
)


def mask_pii(
    text: str,
    known_names: list[str] | None = None
) -> str:

    if not isinstance(text, str):
        raise TypeError("Text must be a string")

    masked = UPI_PATTERN.sub("[UPI_MASKED]", text)

    masked = EMAIL_PATTERN.sub("[EMAIL_MASKED]", masked)

    masked = PHONE_PATTERN.sub("[PHONE_MASKED]", masked)

    masked = AWB_PATTERN.sub("[AWB_MASKED]", masked)

    for name in known_names or []:

        if name and len(name.strip()) >= 2:

            masked = re.sub(
                re.escape(name.strip()),
                "[CUSTOMER_NAME]",
                masked,
                flags=re.IGNORECASE
            )

    # Never send explicitly labelled address fields to the LLM.
    masked = ADDRESS_PATTERN.sub(
        "[ADDRESS_FIELD_REDACTED]",
        masked
    )

    # For free-form address messages, do not expose the original
    # address to the external model. Address extraction remains local.
    if ADDRESS_HINT.search(masked):

        return (
            "[CUSTOMER_ADDRESS_MESSAGE_REDACTED]. "
            "Determine only the delivery-related intent. "
            "Do not infer or reconstruct address information."
        )

    return masked