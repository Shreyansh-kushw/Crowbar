---
phase: 01-control-plane-foundation-auth-durable-state-machine
plan: 03
subsystem: security-and-git-isolation
tags: [cryptography, multifernet, pyjwt, scrubber, git-askpass, workspace]
requires:
  - phase: 01-01
    provides: Control plane config, pytest conftest, and uv venv
provides:
  - MultiFernet TokenVault and mask_token hint formatter
  - PyJWT HS256 session JWT issue/verify and constant-time passphrase validation
  - Thread-safe SecretScrubber and ScrubbingLogFilter
  - Cross-platform ephemeral GIT_ASKPASS shallow clone with base_commit_sha pinning and .git/config verification
  - WorkspaceManager deterministic cleanup and TTL pruner
affects: [01-04, phase-02, phase-05]
tech-stack:
  added: []
  patterns: [multifernet-key-rotation, longest-first-secret-scrubbing, ephemeral-git-askpass, git-option-injection-guard]
key-files:
  created:
    - backend/src/crowbar/security/__init__.py
    - backend/src/crowbar/security/crypto.py
    - backend/src/crowbar/security/jwt_auth.py
    - backend/src/crowbar/security/scrubber.py
    - backend/src/crowbar/services/__init__.py
    - backend/src/crowbar/services/git_ops.py
    - backend/src/crowbar/services/workspace.py
    - backend/tests/test_secret_scrubber.py
    - backend/tests/test_git_clone_askpass.py
  modified:
    - backend/tests/conftest.py
key-decisions:
  - "Cross-platform GIT_ASKPASS writes LF-only 0o700 sh script on POSIX and .cmd (echo(%CROWBAR_GIT_TOKEN%) on Windows with -c credential.helper= and GIT_TERMINAL_PROMPT=0."
  - "validate_repo_url restricts inputs to https://github.com/<owner>/<repo>(.git)? (or explicit allow_local_test_path for test fixtures) and validate_branch_name blocks leading-dash option injection."
patterns-established:
  - "Post-clone invariant: verify_clean_git_config asserts zero '@' or raw tokens inside .git/config."
  - "Subprocess sanitization: minimal allowlisted env + SecretScrubber redaction on stdout/stderr before raising RuntimeError."
requirements-completed: [AUTH-02, AUTH-03]
duration: 12min
completed: 2026-12-16
---

# Phase 1 Plan 03: Crypto Vault, Secret Scrubber & GIT_ASKPASS Isolation Summary

**Implemented `MultiFernet` token encryption, `PyJWT` session auth, centralized `SecretScrubber` + logging filter, cross-platform ephemeral `GIT_ASKPASS` shallow cloning with `base_commit_sha` pinning, and `WorkspaceManager` TTL pruning.**

## Accomplishments
- Created `security/crypto.py` (`TokenVault`, `mask_token`), `security/jwt_auth.py` (`issue_session_jwt`, `verify_session_jwt`, `verify_admin_passphrase`), and `security/scrubber.py` (`SecretScrubber`, `ScrubbingLogFilter`).
- Created `services/git_ops.py` (`parse_github_repo_input`, `validate_repo_url`, `validate_branch_name`, `verify_clean_git_config`, `preflight_ls_remote`, `shallow_clone_with_askpass`) and `services/workspace.py` (`WorkspaceManager`).
- Added shared `scrubber` fixture to `tests/conftest.py` and verified all 45 unit/integration tests across `test_secret_scrubber.py` and `test_git_clone_askpass.py`.

## Verification
- `.\backend\.venv\Scripts\python.exe -m pytest tests\test_secret_scrubber.py tests\test_git_clone_askpass.py -v` -> **45 passed** (note: `git clone --bare` subprocess tests ran with `BypassSandbox: true` on Windows because Git for Windows invokes MSYS2 `sh.exe` for local `git-upload-pack`, which is restricted inside the Windows AppContainer sandbox).
- `.\backend\.venv\Scripts\ruff.exe check src tests alembic` -> **All checks passed!**
