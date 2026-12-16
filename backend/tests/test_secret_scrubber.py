"""Tests for MultiFernet TokenVault, PyJWT session auth, and SecretScrubber."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.fernet import Fernet, InvalidToken

from crowbar.security.crypto import TokenVault, mask_token
from crowbar.security.jwt_auth import (
    issue_session_jwt,
    verify_admin_passphrase,
    verify_session_jwt,
)
from crowbar.security.scrubber import ScrubbingLogFilter, SecretScrubber


def test_token_vault_roundtrip_and_rotation() -> None:
    key1 = Fernet.generate_key().decode("ascii")
    key2 = Fernet.generate_key().decode("ascii")
    vault1 = TokenVault(key1)

    secret = "ghp_ExampleSecretTokenValue1234567890"
    ciphertext = vault1.encrypt(secret)
    assert secret not in ciphertext
    assert vault1.decrypt(ciphertext) == secret

    # Rotate with key2 as primary and key1 as fallback
    vault_rotated = TokenVault(f"{key2}, {key1}")
    assert vault_rotated.decrypt(ciphertext) == secret
    rotated_ct = vault_rotated.rotate(ciphertext)
    assert rotated_ct != ciphertext

    # Only key2 can decrypt after key1 is retired
    vault2_only = TokenVault(key2)
    assert vault2_only.decrypt(rotated_ct) == secret
    with pytest.raises(InvalidToken):
        vault1.decrypt(rotated_ct)


def test_token_vault_rejects_invalid_keys() -> None:
    with pytest.raises(ValueError, match="Fernet"):
        TokenVault("")
    with pytest.raises(ValueError, match="Fernet"):
        TokenVault("not-a-valid-fernet-key")


@pytest.mark.parametrize(
    ("raw_token", "expected_prefix", "expected_suffix"),
    [
        ("ghp_1234567890abcdef1234", "ghp_...", "1234"),
        ("github_pat_11AA22BB33CC44DD55EE66_xyz9", "github_pat_...", "xyz9"),
        ("shorttoken99", "***...", "en99"),
    ],
)
def test_mask_token_hides_middle_and_short_tokens(
    raw_token: str,
    expected_prefix: str,
    expected_suffix: str,
) -> None:
    masked = mask_token(raw_token)
    assert raw_token not in masked
    assert masked.startswith(expected_prefix)
    assert masked.endswith(expected_suffix)
    assert mask_token("abcd") == "***"
    assert mask_token("") == "***"


def test_jwt_issue_verify_and_passphrase_check(test_jwt_secret: str) -> None:
    token = issue_session_jwt("admin", "passphrase", test_jwt_secret, ttl_hours=2)
    claims = verify_session_jwt(token, test_jwt_secret)
    assert claims["sub"] == "admin"
    assert claims["auth_mode"] == "passphrase"
    assert claims["exp"] > claims["iat"]

    with pytest.raises(jwt.InvalidTokenError):
        verify_session_jwt(token, "wrong-secret")

    expired = jwt.encode(
        {
            "sub": "admin",
            "auth_mode": "passphrase",
            "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
        },
        test_jwt_secret,
        algorithm="HS256",
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        verify_session_jwt(expired, test_jwt_secret)

    assert verify_admin_passphrase("correct-horse", "correct-horse") is True
    assert verify_admin_passphrase("wrong", "correct-horse") is False
    assert verify_admin_passphrase("", "") is False
    assert verify_admin_passphrase("anything", "") is False


@pytest.mark.parametrize(
    ("raw_input", "expected_marker"),
    [
        ("token=ghp_1234567890abcdef1234567890", "[REDACTED:github_token]"),
        ("pat=github_pat_11ABCDEF1234567890_abcdef1234567890", "[REDACTED:github_token]"),
        ("oauth=gho_1234567890abcdef1234567890", "[REDACTED:github_token]"),
        ("user=ghu_1234567890abcdef1234567890", "[REDACTED:github_token]"),
        ("server=ghs_1234567890abcdef1234567890", "[REDACTED:github_token]"),
        ("refresh=ghr_1234567890abcdef1234567890", "[REDACTED:github_token]"),
        ("openai=sk-proj-1234567890abcdefghijklmnop", "[REDACTED:api_key]"),
        ("anthropic=sk-ant-api03-1234567890abcdefghijklmnop", "[REDACTED:api_key]"),
        ("Authorization: Bearer super_secret_jwt_token_value", "[REDACTED:credential]"),
        ("Authorization: Basic dXNlcjpwYXNz", "[REDACTED:credential]"),
        ("https://x-access-token:tok123456@github.com/org/repo.git", "[REDACTED:credential]"),
        ("https://alice:hunter2@example.com/org/repo.git", "[REDACTED:credential]"),
    ],
)
def test_scrubber_redacts_known_patterns(
    scrubber: SecretScrubber,
    raw_input: str,
    expected_marker: str,
) -> None:
    scrubbed = scrubber.scrub(raw_input)
    assert expected_marker in scrubbed
    # Ensure secret bodies do not survive
    assert "1234567890abcdef" not in scrubbed
    assert "super_secret_jwt_token_value" not in scrubbed
    assert "dXNlcjpwYXNz" not in scrubbed
    assert "tok123456" not in scrubbed
    assert "hunter2" not in scrubbed


def test_scrubber_registered_secrets_longest_first_and_dict(scrubber: SecretScrubber) -> None:
    scrubber.register_secret("my-secret")
    scrubber.register_secret("my-secret-longer-value")

    payload = {
        "message": "failed with my-secret-longer-value and my-secret",
        "nested": ["ok", {"url": "https://bob:pass123@github.com/a/b.git"}],
        "count": 3,
    }
    scrubbed = scrubber.scrub_dict(payload)
    assert "my-secret-longer-value" not in scrubbed["message"]
    assert "my-secret" not in scrubbed["message"]
    assert "pass123" not in scrubbed["nested"][1]["url"]
    assert scrubbed["count"] == 3


def test_scrubbing_log_filter_sanitizes_records(
    scrubber: SecretScrubber,
    caplog: pytest.LogCaptureFixture,
) -> None:
    scrubber.register_secret("registered_custom_token_999")
    test_logger = logging.getLogger("crowbar.test.scrubber")
    test_logger.setLevel(logging.INFO)
    log_filter = ScrubbingLogFilter(scrubber)
    test_logger.addFilter(log_filter)
    try:
        with caplog.at_level(logging.INFO, logger="crowbar.test.scrubber"):
            test_logger.info(
                "Cloning with ghp_abcdef1234567890abcdef and %s",
                "registered_custom_token_999",
            )
    finally:
        test_logger.removeFilter(log_filter)

    assert len(caplog.records) == 1
    rendered = caplog.records[0].getMessage()
    assert "ghp_abcdef1234567890abcdef" not in rendered
    assert "registered_custom_token_999" not in rendered
    assert "[REDACTED:github_token]" in rendered
    assert "[REDACTED:credential]" in rendered
