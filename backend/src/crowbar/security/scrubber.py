"""Centralized secret scrubber and Python logging filter."""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Mapping
from typing import Any

_GITHUB_TOKEN_RE = re.compile(
    r"\b(?:github_pat_[A-Za-z0-9_]{12,}|(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{10,})\b"
)
_API_KEY_RE = re.compile(
    r"\b(?:sk-ant-[A-Za-z0-9_-]{12,}|sk-(?:proj-)?[A-Za-z0-9_-]{16,})\b"
)
_AUTH_HEADER_RE = re.compile(r"(?i)(Authorization\s*:\s*(?:Bearer|Basic)\s+)[^\s\"',;]+")
_X_ACCESS_TOKEN_RE = re.compile(r"(?i)(x-access-token:)[^\s@/\"']+")
_URL_USERINFO_RE = re.compile(r"(https?://)[^/\s:@]+(?::[^/\s@]+)?@")


def _replacement_for_secret(secret: str) -> str:
    if _GITHUB_TOKEN_RE.fullmatch(secret):
        return "[REDACTED:github_token]"
    if _API_KEY_RE.fullmatch(secret):
        return "[REDACTED:api_key]"
    return "[REDACTED:credential]"


class SecretScrubber:
    """Thread-safe redactor for registered secrets and known credential patterns."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._secrets: set[str] = set()

    def register_secret(self, value: str | None) -> None:
        """Register an active secret string for deterministic exact redaction."""
        if not value or len(value) < 4:
            return
        with self._lock:
            self._secrets.add(value)

    def unregister_secret(self, value: str | None) -> None:
        """Remove a previously registered secret string."""
        if not value:
            return
        with self._lock:
            self._secrets.discard(value)

    def scrub(self, text: str) -> str:
        """Redact registered secrets (longest-first) and credential regex patterns."""
        if not text:
            return text

        result = text
        with self._lock:
            ordered_secrets = sorted(self._secrets, key=len, reverse=True)

        for secret in ordered_secrets:
            if secret in result:
                result = result.replace(secret, _replacement_for_secret(secret))

        result = _GITHUB_TOKEN_RE.sub("[REDACTED:github_token]", result)
        result = _API_KEY_RE.sub("[REDACTED:api_key]", result)
        result = _AUTH_HEADER_RE.sub(r"\1[REDACTED:credential]", result)
        result = _X_ACCESS_TOKEN_RE.sub(r"\1[REDACTED:credential]", result)
        result = _URL_USERINFO_RE.sub(r"\1[REDACTED:credential]@", result)
        return result

    def scrub_dict(self, data: Any) -> Any:
        """Recursively scrub strings inside mappings, lists, tuples, and sets."""
        if isinstance(data, str):
            return self.scrub(data)
        if isinstance(data, Mapping):
            return {
                (self.scrub(k) if isinstance(k, str) else k): self.scrub_dict(v)
                for k, v in data.items()
            }
        if isinstance(data, list):
            return [self.scrub_dict(item) for item in data]
        if isinstance(data, tuple):
            return tuple(self.scrub_dict(item) for item in data)
        if isinstance(data, set):
            return {self.scrub_dict(item) for item in data}
        return data


class ScrubbingLogFilter(logging.Filter):
    """Python logging filter that scrubs LogRecord messages, args, and exception text."""

    def __init__(self, scrubber: SecretScrubber, name: str = "") -> None:
        super().__init__(name=name)
        self._scrubber = scrubber

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._scrubber.scrub(record.msg)
        elif record.msg is not None:
            record.msg = self._scrubber.scrub(str(record.msg))

        if record.args:
            if isinstance(record.args, Mapping):
                record.args = self._scrubber.scrub_dict(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    self._scrubber.scrub(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, str):
                record.args = self._scrubber.scrub(record.args)

        if isinstance(record.exc_text, str):
            record.exc_text = self._scrubber.scrub(record.exc_text)

        return True
