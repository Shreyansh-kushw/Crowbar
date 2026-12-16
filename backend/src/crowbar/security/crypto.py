"""Symmetric token vault using MultiFernet and safe token hint masking."""

from __future__ import annotations

from cryptography.fernet import Fernet, MultiFernet

_KNOWN_TOKEN_PREFIXES = (
    "github_pat_",
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "sk-ant-",
    "sk-proj-",
    "sk-",
)


class TokenVault:
    """Encrypt, decrypt, and rotate GitHub tokens with MultiFernet key rings."""

    def __init__(self, raw_keys: str) -> None:
        if not isinstance(raw_keys, str):
            raise TypeError("CROWBAR_ENCRYPTION_KEY must be a comma-separated Fernet key string")

        parts = [part.strip() for part in raw_keys.split(",") if part.strip()]
        if not parts:
            raise ValueError("At least one valid Fernet key is required")

        fernets: list[Fernet] = []
        for part in parts:
            try:
                fernets.append(Fernet(part.encode("ascii")))
            except (ValueError, TypeError, UnicodeEncodeError) as exc:
                raise ValueError(f"Invalid Fernet key in CROWBAR_ENCRYPTION_KEY: {exc}") from exc

        self._multi_fernet = MultiFernet(fernets)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a plaintext secret into an ASCII Fernet token."""
        return self._multi_fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt an ASCII Fernet token back into plaintext."""
        return self._multi_fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")

    def rotate(self, ciphertext: str) -> str:
        """Re-encrypt an existing ciphertext under the current primary Fernet key."""
        return self._multi_fernet.rotate(ciphertext.encode("ascii")).decode("ascii")


def mask_token(token: str) -> str:
    """Return a non-recoverable masked hint (`prefix...last4` or `***...last4`)."""
    cleaned = token.strip()
    if len(cleaned) <= 4:
        return "***"
    if len(cleaned) <= 8:
        return f"***...{cleaned[-2:]}"
    if len(cleaned) <= 12:
        return f"***...{cleaned[-4:]}"

    for prefix in _KNOWN_TOKEN_PREFIXES:
        if cleaned.startswith(prefix) and len(cleaned) > len(prefix) + 4:
            return f"{prefix}...{cleaned[-4:]}"

    return f"{cleaned[:4]}...{cleaned[-4:]}"
