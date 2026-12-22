"""Hashes, tokens and encryption."""

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta
from functools import lru_cache

import jwt
from cryptography.fernet import Fernet

from app.core import clock
from app.core.config import get_settings

ACCESS_MINUTES = 15
# No 0/O, 1/I/L: these codes are read out loud and typed on small screens
ACTIVATION_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def email_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def activation_code() -> str:
    return "".join(secrets.choice(ACTIVATION_LETTERS) for _ in range(10))


def keyed_hash(value: str) -> str:
    """With a secret key, so a stolen table can't be reversed by trying all 6-digit codes."""
    return hmac.new(get_settings().secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def access_token(session_id: uuid.UUID, employee_id: uuid.UUID) -> str:
    now = clock.now()
    claims = {
        "sid": str(session_id),
        "sub": str(employee_id),
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_MINUTES),
    }
    return jwt.encode(claims, get_settings().secret_key, algorithm="HS256")


def read_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID] | None:
    try:
        claims = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "sid"], "verify_exp": False, "verify_iat": False},
        )
        if claims["exp"] <= clock.now().timestamp():
            return None
        return uuid.UUID(claims["sid"]), uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


@lru_cache
def _box(key: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def encrypt(data: bytes) -> bytes:
    return _box(get_settings().data_key).encrypt(data)


def decrypt(data: bytes) -> bytes:
    return _box(get_settings().data_key).decrypt(data)
