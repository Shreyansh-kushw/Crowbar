"""Guarded 14-state RunState finite-state machine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crowbar.db.models import Run, RunState

TERMINAL_RUN_STATES: frozenset[RunState] = frozenset(
    {
        RunState.COMPLETED,
        RunState.COMPLETED_WITH_TEST_WARNINGS,
        RunState.FAILED,
        RunState.CANCELLED,
    }
)

ACTIVE_RUN_STATES: frozenset[RunState] = frozenset(
    state for state in RunState if state not in TERMINAL_RUN_STATES
)

ALLOWED_TRANSITIONS: dict[RunState, frozenset[RunState]] = {
    RunState.QUEUED: frozenset({RunState.CLONING, RunState.FAILED, RunState.CANCELLED}),
    RunState.CLONING: frozenset({RunState.AUDITING, RunState.FAILED, RunState.CANCELLED}),
    RunState.AUDITING: frozenset(
        {RunState.PLANNING, RunState.COMPLETED, RunState.FAILED, RunState.CANCELLED}
    ),
    RunState.PLANNING: frozenset(
        {RunState.AWAITING_APPROVAL, RunState.FAILED, RunState.CANCELLED}
    ),
    RunState.AWAITING_APPROVAL: frozenset(
        {RunState.PREPARING_SANDBOX, RunState.PLANNING, RunState.FAILED, RunState.CANCELLED}
    ),
    RunState.PREPARING_SANDBOX: frozenset(
        {RunState.BASELINE_TESTING, RunState.FAILED, RunState.CANCELLED}
    ),
    RunState.BASELINE_TESTING: frozenset(
        {RunState.MIGRATING, RunState.FAILED, RunState.CANCELLED}
    ),
    RunState.MIGRATING: frozenset({RunState.VERIFYING, RunState.FAILED, RunState.CANCELLED}),
    RunState.VERIFYING: frozenset({RunState.PUBLISHING_PR, RunState.FAILED, RunState.CANCELLED}),
    RunState.PUBLISHING_PR: frozenset(
        {
            RunState.COMPLETED,
            RunState.COMPLETED_WITH_TEST_WARNINGS,
            RunState.FAILED,
            RunState.CANCELLED,
        }
    ),
    RunState.COMPLETED: frozenset(),
    RunState.COMPLETED_WITH_TEST_WARNINGS: frozenset(),
    RunState.FAILED: frozenset(),
    RunState.CANCELLED: frozenset(),
}

_MUTABLE_RUN_FIELDS: frozenset[str] = frozenset(
    {
        "base_commit_sha",
        "resumed_from_checkpoint",
        "heartbeat_at",
        "clone_stats_json",
        "inventory_summary_json",
        "error_summary",
        "started_at",
        "completed_at",
    }
)


class InvalidTransitionError(ValueError):
    """Raised when attempting an illegal RunState transition."""


class RunNotFoundError(LookupError):
    """Raised when the target Run row does not exist."""


def validate_transition(current_state: RunState, target_state: RunState) -> None:
    """Validate that moving from `current_state` to `target_state` is permitted."""
    allowed = ALLOWED_TRANSITIONS.get(current_state, frozenset())
    if target_state not in allowed:
        raise InvalidTransitionError(
            f"Illegal RunState transition: {current_state.value} -> {target_state.value}"
        )


async def transition_run_state(
    session: AsyncSession,
    run_id: uuid.UUID,
    target_state: RunState,
    *,
    commit: bool = True,
    **updates: Any,
) -> Run:
    """Lock the Run row (`SELECT ... FOR UPDATE`), validate FSM transition, and persist."""
    unsupported = set(updates.keys()) - _MUTABLE_RUN_FIELDS
    if unsupported:
        raise ValueError(f"Unsupported Run update field(s): {', '.join(sorted(unsupported))}")

    stmt = select(Run).where(Run.id == run_id).with_for_update()
    result = await session.execute(stmt)
    run = result.scalar_one_or_none()
    if run is None:
        raise RunNotFoundError(f"Run {run_id} not found")

    validate_transition(run.status, target_state)

    now = datetime.now(UTC)
    run.status = target_state
    if target_state in ACTIVE_RUN_STATES and run.started_at is None and "started_at" not in updates:
        run.started_at = now
    if target_state in TERMINAL_RUN_STATES and "completed_at" not in updates:
        run.completed_at = now

    for field, value in updates.items():
        setattr(run, field, value)

    await session.flush()
    if commit:
        await session.commit()
    return run
