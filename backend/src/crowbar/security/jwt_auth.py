"""Session JWT signing/verification (HS256) and constant-time passphrase validation."""

from __future__ import annotations

import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt


def issue_session_jwt(
    subject: str,
    auth_mode: str,
    secret: str,
    ttl_hours: int = 12,
) -> str:
    """Issue a signed HS256 dashboard session JWT."""
    if not secret:
        raise ValueError("JWT signing secret must not be empty")
    if not subject:
        raise ValueError("JWT subject must not be empty")
    if ttl_hours <= 0:
        raise ValueError("ttl_hours must be positive")

    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "auth_mode": auth_mode,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=ttl_hours)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def verify_session_jwt(token: str, secret: str) -> dict[str, Any]:
    """Verify an HS256 dashboard session JWT and return its decoded claims."""
    if not secret:
        raise ValueError("JWT signing secret must not be empty")
    if not token:
        raise jwt.InvalidTokenError("Session token must not be empty")

    claims = jwt.decode(
        token,
        secret,
        algorithms=["HS256"],
        options={"require": ["sub", "auth_mode", "iat", "exp"]},
    )
    return dict(claims)


def verify_admin_passphrase(candidate: str, expected: str) -> bool:
    """Validate an admin passphrase in constant time, rejecting empty expected secrets."""
    if not expected or not candidate:
        return False
    return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))
