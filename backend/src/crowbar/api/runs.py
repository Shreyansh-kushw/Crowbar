"""Run inspection, cleanup, and race-free replayable SSE streaming endpoints."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crowbar.api.deps import (
    AuthenticatedUser,
    get_current_user,
    get_db,
    get_settings_dep,
    get_valkey,
)
from crowbar.api.repos import RunSummaryResponse, _run_to_response
from crowbar.config import Settings
from crowbar.db.models import Run, RunEvent
from crowbar.orchestrator.fsm import TERMINAL_RUN_STATES
from crowbar.services.telemetry import run_events_channel
from crowbar.services.workspace import WorkspaceManager

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


def _parse_after_seq(
    after_seq: int | None,
    last_event_id: str | None,
) -> int:
    if after_seq is not None and after_seq >= 0:
        return after_seq
    if last_event_id:
        try:
            parsed = int(last_event_id.strip())
            if parsed >= 0:
                return parsed
        except ValueError:
            pass
    return 0


def _serialize_run_event(ev: RunEvent) -> dict[str, Any]:
    return {
        "id": ev.id,
        "run_id": str(ev.run_id),
        "seq": ev.seq,
        "event_type": ev.event_type,
        "stage": ev.stage,
        "level": ev.level,
        "message": ev.message,
        "payload": ev.payload_json,
        "is_terminal": ev.is_terminal,
        "created_at": ev.created_at.isoformat(),
    }


@router.get("", response_model=list[RunSummaryResponse])
async def list_runs(
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[RunSummaryResponse]:
    """List recent runs across all repositories."""
    rows = (
        await session.execute(
            select(Run).order_by(Run.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return [_run_to_response(row) for row in rows]


@router.get("/{run_id}", response_model=RunSummaryResponse)
async def get_run(
    run_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> RunSummaryResponse:
    """Return a single run's metadata and current state."""
    run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return _run_to_response(run)


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(
    run_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> Response:
    """Delete a run record and deterministically clean its cloned workspace directory."""
    run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    WorkspaceManager(
        settings.crowbar_workspace_dir,
        ttl_hours=settings.crowbar_workspace_ttl_hours,
    ).delete_run_workspace(run_id)
    await session.delete(run)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{run_id}/events", response_class=EventSourceResponse)
async def stream_run_events(
    run_id: uuid.UUID,
    request: Request,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    valkey: Annotated[Any, Depends(get_valkey)],
    after_seq: int | None = Query(default=None, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> AsyncIterable[ServerSentEvent]:
    """Stream replayable, deduplicated, secret-scrubbed run events via SSE."""
    run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    cursor = _parse_after_seq(after_seq, last_event_id)
    heartbeat_seconds = float(getattr(request.app.state, "sse_heartbeat_seconds", 15.0))
    channel = run_events_channel(run_id)

    # Subscribe BEFORE querying PG so no in-flight events are missed between replay and live tail.
    pubsub = valkey.pubsub()
    await pubsub.subscribe(channel)
    live_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def _pump_pubsub() -> None:
        async for raw_msg in pubsub.listen():
            if raw_msg.get("type") != "message":
                continue
            raw_data = raw_msg.get("data")
            if isinstance(raw_data, bytes):
                raw_data = raw_data.decode("utf-8", errors="replace")
            if isinstance(raw_data, str):
                await live_queue.put(json.loads(raw_data))

    listener_task = asyncio.create_task(_pump_pubsub())
    try:
        rows = (
            await session.execute(
                select(RunEvent)
                .where(RunEvent.run_id == run_id, RunEvent.seq > cursor)
                .order_by(RunEvent.seq.asc())
            )
        ).scalars().all()

        high_water = cursor
        saw_terminal = False
        for row in rows:
            ev_data = _serialize_run_event(row)
            seq = int(ev_data["seq"])
            high_water = max(high_water, seq)
            yield ServerSentEvent(
                id=str(seq),
                event=str(ev_data["event_type"]),
                data=ev_data,
            )
            if ev_data.get("is_terminal"):
                saw_terminal = True

        await session.refresh(run)
        if saw_terminal or run.status in TERMINAL_RUN_STATES:
            return

        while not await request.is_disconnected():
            try:
                ev_data = await asyncio.wait_for(
                    live_queue.get(),
                    timeout=heartbeat_seconds,
                )
            except TimeoutError:
                yield ServerSentEvent(comment="heartbeat")
                continue

            seq = int(ev_data["seq"])
            if seq <= high_water:
                continue
            high_water = seq
            yield ServerSentEvent(
                id=str(seq),
                event=str(ev_data["event_type"]),
                data=ev_data,
            )
            if ev_data.get("is_terminal"):
                break
    finally:
        listener_task.cancel()
        try:
            await listener_task
        except asyncio.CancelledError:
            pass
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
