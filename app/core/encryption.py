
import json

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


class EncryptionError(Exception):
    pass


def get_fernet():

    key = settings.outbox_encryption_key

    if not key:
        raise EncryptionError(
            "OUTBOX_ENCRYPTION_KEY is not configured"
        )

    try:
        return Fernet(key.encode("utf-8"))

    except Exception as exc:
        raise EncryptionError(
            "Invalid encryption configuration"
        ) from exc


def encrypt_text(value: str) -> str:

    token = get_fernet().encrypt(
        value.encode("utf-8")
    )

    return token.decode("utf-8")


def decrypt_text(ciphertext: str) -> str:

    try:
        value = get_fernet().decrypt(
            ciphertext.encode("utf-8")
        )

        return value.decode("utf-8")

    except (InvalidToken, UnicodeDecodeError) as exc:
        raise EncryptionError(
            "Unable to decrypt stored data"
        ) from exc


def encrypt_json(value: dict) -> str:

    serialized = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":")
    )

    return encrypt_text(serialized)


def decrypt_json(ciphertext: str) -> dict:

    try:
        value = json.loads(
            decrypt_text(ciphertext)
        )

        if not isinstance(value, dict):
            raise EncryptionError(
                "Encrypted session must contain an object"
            )

        return value

    except json.JSONDecodeError as exc:
        raise EncryptionError(
            "Encrypted session contains invalid JSON"
        ) from exc
