import asyncio
import math

from datetime import datetime, timedelta, timezone

import jwt

from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from app.config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    ALGORITHM,
    SECRET_KEY,
)


# Configure recommended password hashing
password_hash = PasswordHash.recommended()


# Used when an email does not exist
DUMMY_HASH = password_hash.hash(
    "dummy-password-for-login-verification"
)


async def hash_password(password: str) -> str:
    """Hash a plain-text password."""

    return await asyncio.to_thread(
        password_hash.hash,
        password
    )


async def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    """Verify a password against its stored hash."""

    return await asyncio.to_thread(
        password_hash.verify,
        plain_password,
        hashed_password
    )


def create_access_token(user_id: int) -> str:
    """Generate a signed JWT access token."""

    now = datetime.now(timezone.utc)

    expire = now + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expire,
        "type": "access"
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


def decode_access_token_claims(token: str) -> dict:
    """Validate an access token and return its claims."""

    payload = jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM],
        options={
            "require": ["sub", "iat", "exp", "type"]
        }
    )

    if payload.get("type") != "access":

        raise InvalidTokenError(
            "Invalid token type"
        )

    subject = payload.get("sub")

    if not isinstance(subject, str):

        raise InvalidTokenError(
            "Invalid token subject"
        )

    if not subject.isascii() or not subject.isdigit():

        raise InvalidTokenError(
            "Invalid user ID"
        )

    if len(subject) > 19:

        raise InvalidTokenError(
            "Invalid user ID"
        )

    user_id = int(subject)

    if not 1 <= user_id <= 9223372036854775807:

        raise InvalidTokenError(
            "Invalid user ID"
        )

    expiration = payload.get("exp")

    if (
        isinstance(expiration, bool)
        or not isinstance(expiration, (int, float))
        or not math.isfinite(expiration)
    ):

        raise InvalidTokenError(
            "Invalid token expiration"
        )

    return payload


def decode_access_token(token: str) -> int:
    """Return the authenticated user ID."""

    payload = decode_access_token_claims(token)

    return int(payload["sub"])