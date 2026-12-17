"""SQLAlchemy 2.x async ORM models and canonical 14-state RunState enum."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

_JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    """Base declarative class for Crowbar PostgreSQL domain tables."""


class RunState(StrEnum):
    """Canonical v1 run finite-state machine states."""

    QUEUED = "QUEUED"
    CLONING = "CLONING"
    AUDITING = "AUDITING"
    PLANNING = "PLANNING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    PREPARING_SANDBOX = "PREPARING_SANDBOX"
    BASELINE_TESTING = "BASELINE_TESTING"
    MIGRATING = "MIGRATING"
    VERIFYING = "VERIFYING"
    PUBLISHING_PR = "PUBLISHING_PR"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_TEST_WARNINGS = "COMPLETED_WITH_TEST_WARNINGS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class GitHubConnection(Base):
    """Encrypted GitHub OAuth or PAT credentials stored in the vault."""

    __tablename__ = "github_connections"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    auth_type: Mapped[str] = mapped_column(String(16), nullable=False)
    github_login: Mapped[str] = mapped_column(String(100), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(_JSONType, nullable=False, default=list)
    token_hint: Mapped[str] = mapped_column(String(64), nullable=False)
    encrypted_token: Mapped[str] = mapped_column(Text, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    repositories: Mapped[list[Repository]] = relationship(back_populates="github_connection")


class Repository(Base):
    """Connected GitHub repository metadata."""

    __tablename__ = "repositories"
    __table_args__ = (
        CheckConstraint(
            "NOT is_private OR github_connection_id IS NOT NULL",
            name="ck_repositories_private_requires_connection",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name: Mapped[str] = mapped_column(String(201), unique=True, nullable=False)
    repo_url: Mapped[str] = mapped_column(String(512), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(128), nullable=False, default="main")
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    github_connection_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("github_connections.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    github_connection: Mapped[GitHubConnection | None] = relationship(back_populates="repositories")
    runs: Mapped[list[Run]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )


class Run(Base):
    """Modernization run persisted across worker restarts and LangGraph checkpoints."""

    __tablename__ = "runs"
    __table_args__ = (
        Index("ix_runs_repository_created_at", "repository_id", "created_at"),
        Index("ix_runs_status_heartbeat_at", "status", "heartbeat_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
    )
    branch: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[RunState] = mapped_column(
        Enum(RunState, name="run_state", create_type=True),
        nullable=False,
        default=RunState.QUEUED,
    )
    phase_scope: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="foundation",
        server_default="foundation",
    )
    base_commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_event_seq: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    resumed_from_checkpoint: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clone_stats_json: Mapped[dict[str, Any] | None] = mapped_column(_JSONType, nullable=True)
    inventory_summary_json: Mapped[dict[str, Any] | None] = mapped_column(_JSONType, nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    repository: Mapped[Repository] = relationship(back_populates="runs")
    events: Mapped[list[RunEvent]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )


class RunEvent(Base):
    """Monotonically ordered, secret-scrubbed telemetry events for a run."""

    __tablename__ = "run_events"
    __table_args__ = (
        UniqueConstraint("run_id", "seq", name="uq_run_events_run_id_seq"),
        Index("ix_run_events_run_id_seq", "run_id", "seq"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[dict[str, Any] | None] = mapped_column(_JSONType, nullable=True)
    is_terminal: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    run: Mapped[Run] = relationship(back_populates="events")


class AuditReport(Base):
    """Immutable Stage 1 static audit report snapshot for a run (D-12, D-13)."""

    __tablename__ = "audit_reports"
    __table_args__ = (
        UniqueConstraint("run_id", "report_hash", name="uq_audit_reports_run_id_report_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    base_commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    report_json: Mapped[dict[str, Any]] = mapped_column(_JSONType, nullable=False)
    report_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class PlanRevision(Base):
    """Append-only hash-pinned upgrade plan revision (D-13)."""

    __tablename__ = "plan_revisions"
    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "revision_number",
            name="uq_plan_revisions_run_id_revision_number",
        ),
        Index("ix_plan_revisions_run_id_revision_number", "run_id", "revision_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    target_python: Mapped[str] = mapped_column(String(16), nullable=False)
    audit_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audit_reports.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_json: Mapped[dict[str, Any]] = mapped_column(_JSONType, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class RunApproval(Base):
    """Immutable approval snapshot pinning a plan revision and its content hash (D-12, D-13)."""

    __tablename__ = "run_approvals"
    __table_args__ = (
        UniqueConstraint("plan_revision_id", name="uq_run_approvals_plan_revision_id"),
        Index("ix_run_approvals_run_id_created_at", "run_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_revision_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plan_revisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    approver: Mapped[str] = mapped_column(String(128), nullable=False)
    approved_item_ids: Mapped[list[str]] = mapped_column(_JSONType, nullable=False)
    acknowledged_blockers: Mapped[list[str]] = mapped_column(_JSONType, nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(_JSONType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class RunCommand(Base):
    """Durable worker command queue entry for approval and re-plan resume (D-12)."""

    __tablename__ = "run_commands"
    __table_args__ = (
        CheckConstraint("kind IN ('approve', 'replan')", name="ck_run_commands_kind"),
        CheckConstraint(
            "status IN ('pending', 'consumed', 'failed')",
            name="ck_run_commands_status",
        ),
        Index("ix_run_commands_run_id_status_created_at", "run_id", "status", "created_at"),
        Index(
            "uq_run_commands_one_pending_per_run",
            "run_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(_JSONType, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="pending",
        server_default="pending",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DocCache(Base):
    """PostgreSQL TTL cache for external documentation and PyPI responses (D-19)."""

    __tablename__ = "doc_cache"
    __table_args__ = (
        Index("ix_doc_cache_source_package_version", "source", "package", "version"),
        Index("ix_doc_cache_expires_at", "expires_at"),
    )

    cache_key: Mapped[str] = mapped_column(String(512), primary_key=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    package: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    response_json: Mapped[dict[str, Any]] = mapped_column(_JSONType, nullable=False)
    etag: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
