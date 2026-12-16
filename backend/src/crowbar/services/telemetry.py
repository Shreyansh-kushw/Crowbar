"""Scrubbed PostgreSQL + Valkey Pub/Sub run telemetry emitter."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from crowbar.db.models import Run, RunEvent
from crowbar.security.scrubber import SecretScrubber


def run_events_channel(run_id: uuid.UUID | str) -> str:
    """Return the canonical Valkey Pub/Sub channel name for a run."""
    return f"crowbar:run:{run_id}:events"


async def emit_run_event(
    session: AsyncSession,
    valkey: Any,
    scrubber: SecretScrubber,
    run_id: uuid.UUID,
    *,
    event_type: str,
    stage: str,
    level: str,
    message: str,
    payload: dict[str, Any] | None = None,
    is_terminal: bool = False,
) -> dict[str, Any]:
    """Scrub secrets, allocate monotonic `seq`, persist in PG, and publish to Valkey."""
    clean_message = scrubber.scrub(message)
    clean_payload = scrubber.scrub_dict(payload) if payload is not None else None

    seq_stmt = (
        update(Run)
        .where(Run.id == run_id)
        .values(last_event_seq=Run.last_event_seq + 1)
        .returning(Run.last_event_seq)
    )
    seq_result = await session.execute(seq_stmt)
    seq = seq_result.scalar_one()

    event_row = RunEvent(
        run_id=run_id,
        seq=seq,
        event_type=event_type,
        stage=stage,
        level=level,
        message=clean_message,
        payload_json=clean_payload,
        is_terminal=is_terminal,
    )
    session.add(event_row)
    await session.commit()
    await session.refresh(event_row)

    serialized = {
        "id": event_row.id,
        "run_id": str(run_id),
        "seq": seq,
        "event_type": event_type,
        "stage": stage,
        "level": level,
        "message": clean_message,
        "payload": clean_payload,
        "is_terminal": is_terminal,
        "created_at": event_row.created_at.isoformat(),
    }
    if valkey is not None:
        await valkey.publish(run_events_channel(run_id), json.dumps(serialized))
    return serialized
