"""Sealing secrets stored in the database, such as payment gateway
credentials (SR-06).

Fernet (AES-128-CBC with HMAC-SHA256) under ``settings.RENTEN_SECRETS_KEY``.
A sealed value is unreadable and tamper-evident without the key; the key
lives only in the environment. Never log what ``unseal`` returns.
"""

from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class SecretUnreadable(Exception):
    """The sealed value was made with another key or was altered."""


def _fernet() -> Fernet:
    key = getattr(settings, "RENTEN_SECRETS_KEY", "")
    if not key:
        raise ImproperlyConfigured(
            "RENTEN_SECRETS_KEY is not set; see .env.example for how to make one"
        )
    try:
        return Fernet(key)
    except ValueError as error:
        raise ImproperlyConfigured(
            "RENTEN_SECRETS_KEY must be a url-safe base64 key of 32 bytes"
        ) from error


def seal(values: dict[str, str]) -> str:
    return _fernet().encrypt(json.dumps(values, sort_keys=True).encode()).decode()


def unseal(token: str) -> dict[str, Any]:
    try:
        data = _fernet().decrypt(token.encode())
    except InvalidToken as error:
        raise SecretUnreadable("sealed with another key or altered") from error
    values = json.loads(data)
    if not isinstance(values, dict):
        raise SecretUnreadable("not a sealed mapping")
    return values
