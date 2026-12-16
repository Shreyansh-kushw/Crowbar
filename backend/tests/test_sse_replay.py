"""Tests for scrubbed telemetry, SSE Last-Event-ID replay/dedup, heartbeats & pagination."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from httpx import ASGITransport

from crowbar.api.deps import get_db, get_settings_dep, get_valkey
from crowbar.config import Settings
from crowbar.db.models import Repository, Run, RunEvent, RunState
from crowbar.main import app
from crowbar.security.jwt_auth import issue_session_jwt
from crowbar.security.scrubber import SecretScrubber
from crowbar.services.telemetry import emit_run_event, run_events_channel


class _FakePubSub:
    def __init__(self, broker: _FakeValkey, preloaded: list[str] | None = None) -> None:
        self._broker = broker
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._channel: str | None = None
        for item in preloaded or []:
            self._queue.put_nowait({"type": "message", "data": item})

    async def subscribe(self, channel: str) -> None:
        self._channel = channel
        self._broker.subscribers.setdefault(channel, []).append(self._queue)

    async def listen(self) -> AsyncIterator[dict[str, Any]]:
        while True:
            item = await self._queue.get()
            yield item

    async def unsubscribe(self, channel: str) -> None:
        subs = self._broker.subscribers.get(channel, [])
        if self._queue in subs:
            subs.remove(self._queue)

    async def aclose(self) -> None:
        return None


class _FakeValkey:
    def __init__(self, preloaded_messages: list[str] | None = None) -> None:
        self.subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}
        self.published: list[tuple[str, str]] = []
        self._preloaded = preloaded_messages or []

    def pubsub(self) -> _FakePubSub:
        return _FakePubSub(self, preloaded=list(self._preloaded))

    async def publish(self, channel: str, payload: str) -> int:
        self.published.append((channel, payload))
        for q in self.subscribers.get(channel, []):
            await q.put({"type": "message", "data": payload})
        return len(self.subscribers.get(channel, []))


class _FakeResult:
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def scalars(self) -> _FakeResult:
        return self

    def all(self) -> list[Any]:
        return list(self._items)

    def scalar_one_or_none(self) -> Any:
        return self._items[0] if self._items else None

    def scalar_one(self) -> Any:
        return self._items[0]


class _TelemetryStore:
    def __init__(self) -> None:
        self.repos: dict[uuid.UUID, Repository] = {}
        self.runs: dict[uuid.UUID, Run] = {}
        self.events: list[RunEvent] = []
        self._next_event_id = 1


class _TelemetrySession:
    def __init__(self, store: _TelemetryStore) -> None:
        self._store = store
        self._pending: list[Any] = []

    def add(self, obj: Any) -> None:
        if isinstance(obj, Run) and getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if isinstance(obj, RunEvent) and getattr(obj, "id", None) is None:
            obj.id = self._store._next_event_id
            self._store._next_event_id += 1
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(UTC)
        self._pending.append(obj)

    async def commit(self) -> None:
        for obj in self._pending:
            if isinstance(obj, Run):
                self._store.runs[obj.id] = obj
            elif isinstance(obj, RunEvent):
                self._store.events.append(obj)
        self._pending.clear()

    async def refresh(self, obj: Any) -> None:
        return None

    async def execute(self, stmt: Any) -> _FakeResult:
        sql_text = str(stmt)
        params = stmt.compile().params

        if sql_text.startswith("UPDATE runs"):
            run_id = next(v for k, v in params.items() if "id" in k)
            run = self._store.runs[run_id]
            run.last_event_seq += 1
            return _FakeResult([run.last_event_seq])

        if "count(runs.id)" in sql_text:
            repo_id = next(iter(params.values()))
            count = sum(1 for r in self._store.runs.values() if r.repository_id == repo_id)
            return _FakeResult([count])

        if "FROM repositories" in sql_text:
            repo_id = next(iter(params.values()))
            repo = self._store.repos.get(repo_id)
            return _FakeResult([repo] if repo is not None else [])

        if "FROM run_events" in sql_text:
            run_id = params.get("run_id_1")
            cursor = params.get("seq_1", 0)
            matching = [
                ev for ev in self._store.events if ev.run_id == run_id and ev.seq > cursor
            ]
            matching.sort(key=lambda e: e.seq)
            return _FakeResult(matching)

        if "FROM runs" in sql_text:
            if "WHERE runs.id" in sql_text:
                run_id = next(iter(params.values()))
                run = self._store.runs.get(run_id)
                return _FakeResult([run] if run is not None else [])
            if "WHERE runs.repository_id" in sql_text:
                repo_id = params.get("repository_id_1")
                limit = params.get("param_1", 20)
                offset = params.get("param_2", 0)
                runs = [r for r in self._store.runs.values() if r.repository_id == repo_id]
                runs.sort(key=lambda r: r.created_at, reverse=True)
                return _FakeResult(runs[offset : offset + limit])

        return _FakeResult([])


def _parse_sse_frames(body_text: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for block in body_text.strip().split("\n\n"):
        if not block.strip():
            continue
        frame: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith(":"):
                frame["comment"] = line[1:].strip()
            elif line.startswith("id:"):
                frame["id"] = line[3:].strip()
            elif line.startswith("event:"):
                frame["event"] = line[6:].strip()
            elif line.startswith("data:"):
                frame["data"] = json.loads(line[5:].strip())
        frames.append(frame)
    return frames


async def test_emit_run_event_scrubs_increments_seq_and_publishes(
    scrubber: SecretScrubber,
) -> None:
    store = _TelemetryStore()
    repo_id = uuid.uuid4()
    run_id = uuid.uuid4()
    store.runs[run_id] = Run(
        id=run_id,
        repository_id=repo_id,
        branch="main",
        status=RunState.CLONING,
        last_event_seq=0,
    )
    session = _TelemetrySession(store)
    valkey = _FakeValkey()
    fake_pat = "ghp_EmitSecretToken1234567890"
    scrubber.register_secret(fake_pat)

    ev1 = await emit_run_event(
        session,  # type: ignore[arg-type]
        valkey,
        scrubber,
        run_id,
        event_type="log",
        stage="CLONING",
        level="info",
        message=f"Using {fake_pat} for clone",
        payload={"url": f"https://x-access-token:{fake_pat}@github.com/a/b.git"},
    )
    ev2 = await emit_run_event(
        session,  # type: ignore[arg-type]
        valkey,
        scrubber,
        run_id,
        event_type="run_completed",
        stage="COMPLETED",
        level="info",
        message="Done",
        is_terminal=True,
    )

    assert ev1["seq"] == 1
    assert ev2["seq"] == 2
    assert fake_pat not in ev1["message"]
    assert fake_pat not in json.dumps(ev1["payload"])
    assert len(valkey.published) == 2
    assert valkey.published[0][0] == run_events_channel(run_id)


async def test_sse_replay_deduplicates_overlap_emits_heartbeat_and_paginates_runs(
    test_settings: Settings,
) -> None:
    store = _TelemetryStore()
    repo_id = uuid.uuid4()
    store.repos[repo_id] = Repository(
        id=repo_id,
        owner="acme",
        name="app",
        full_name="acme/app",
        repo_url="https://github.com/acme/app.git",
        default_branch="main",
        is_private=False,
    )
    run_id = uuid.uuid4()
    base_time = datetime.now(UTC)
    for idx in range(3):
        rid = run_id if idx == 0 else uuid.uuid4()
        store.runs[rid] = Run(
            id=rid,
            repository_id=repo_id,
            branch="main",
            status=RunState.CLONING if idx == 0 else RunState.COMPLETED,
            last_event_seq=2 if idx == 0 else 0,
            created_at=base_time - timedelta(minutes=idx),
        )

    store.events.extend(
        [
            RunEvent(
                id=1,
                run_id=run_id,
                seq=1,
                event_type="stage_changed",
                stage="CLONING",
                level="info",
                message="seq 1",
                is_terminal=False,
                created_at=base_time,
            ),
            RunEvent(
                id=2,
                run_id=run_id,
                seq=2,
                event_type="log",
                stage="CLONING",
                level="info",
                message="seq 2 [REDACTED:github_token]",
                is_terminal=False,
                created_at=base_time,
            ),
        ]
    )

    # Preload seq=2 (duplicate that must be dropped) into Pub/Sub before seq=3 arrives.
    dup_seq2 = json.dumps(
        {
            "id": 2,
            "run_id": str(run_id),
            "seq": 2,
            "event_type": "log",
            "stage": "CLONING",
            "level": "info",
            "message": "duplicate seq 2",
            "payload": None,
            "is_terminal": False,
            "created_at": base_time.isoformat(),
        }
    )
    valkey = _FakeValkey(preloaded_messages=[dup_seq2])

    async def _override_db() -> AsyncIterator[_TelemetrySession]:
        yield _TelemetrySession(store)

    app.dependency_overrides[get_settings_dep] = lambda: test_settings
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_valkey] = lambda: valkey
    app.state.sse_heartbeat_seconds = 0.05

    jwt_token = issue_session_jwt("operator", "passphrase", test_settings.effective_jwt_secret)
    headers = {"Authorization": f"Bearer {jwt_token}"}

    async def _publish_terminal_soon() -> None:
        await asyncio.sleep(0.09)
        terminal = json.dumps(
            {
                "id": 3,
                "run_id": str(run_id),
                "seq": 3,
                "event_type": "run_completed",
                "stage": "COMPLETED",
                "level": "info",
                "message": "done",
                "payload": None,
                "is_terminal": True,
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        await valkey.publish(run_events_channel(run_id), terminal)

    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            # Verify historical runs pagination
            page = await client.get(
                f"/api/v1/repos/{repo_id}/runs?limit=2&offset=1",
                headers=headers,
            )
            assert page.status_code == 200
            assert page.json()["total"] == 3
            assert len(page.json()["items"]) == 2

            # Verify Last-Event-ID=1 replays seq 2, drops duplicate seq 2, emits heartbeat,
            # and delivers seq 3 terminal event.
            pub_task = asyncio.create_task(_publish_terminal_soon())
            sse_resp = await client.get(
                f"/api/v1/runs/{run_id}/events",
                headers={**headers, "Last-Event-ID": "1"},
            )
            await pub_task
            assert sse_resp.status_code == 200
            frames = _parse_sse_frames(sse_resp.text)
            event_seqs = [int(f["id"]) for f in frames if "id" in f]
            assert event_seqs == [2, 3]
            assert any(f.get("comment") == "heartbeat" for f in frames)
    finally:
        app.dependency_overrides.clear()
        if hasattr(app.state, "sse_heartbeat_seconds"):
            delattr(app.state, "sse_heartbeat_seconds")
