
import hashlib
import json


def generate_idempotency_key(
    awb: str,
    action_type: str,
    payload: dict,
    confirmation_version: int
) -> str:
    """
    Generate a stable key for one confirmed business action.

    The same AWB, action, payload and confirmation version
    always produce the same key.
    """

    if not awb.strip():
        raise ValueError("AWB cannot be empty")

    if not action_type.strip():
        raise ValueError("Action type cannot be empty")

    if confirmation_version < 1:
        raise ValueError(
            "Confirmation version must be positive"
        )

    canonical_payload = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    )

    source = (
        f"{awb}:{action_type}:"
        f"{canonical_payload}:"
        f"v{confirmation_version}"
    )

    digest = hashlib.sha256(
        source.encode("utf-8")
    ).hexdigest()

    return f"ndr-{action_type}-{digest}"
