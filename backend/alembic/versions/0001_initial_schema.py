"""Initial Crowbar control-plane schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-16 00:00:00.000000

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RUN_STATE_VALUES = (
    "QUEUED",
    "CLONING",
    "AUDITING",
    "PLANNING",
    "AWAITING_APPROVAL",
    "PREPARING_SANDBOX",
    "BASELINE_TESTING",
    "MIGRATING",
    "VERIFYING",
    "PUBLISHING_PR",
    "COMPLETED",
    "COMPLETED_WITH_TEST_WARNINGS",
    "FAILED",
    "CANCELLED",
)


def upgrade() -> None:
    run_state_enum = postgresql.ENUM(*_RUN_STATE_VALUES, name="run_state")
    run_state_enum.create(op.get_bind(), checkfirst=True)

    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    op.create_table(
        "github_connections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("auth_type", sa.String(length=16), nullable=False),
        sa.Column("github_login", sa.String(length=100), nullable=False),
        sa.Column("scopes", json_type, nullable=False),
        sa.Column("token_hint", sa.String(length=64), nullable=False),
        sa.Column("encrypted_token", sa.Text(), nullable=False),
        sa.Column(
            "verified_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("name", name="uq_github_connections_name"),
    )

    op.create_table(
        "repositories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("full_name", sa.String(length=201), nullable=False),
        sa.Column("repo_url", sa.String(length=512), nullable=False),
        sa.Column("default_branch", sa.String(length=128), nullable=False),
        sa.Column("is_private", sa.Boolean(), nullable=False),
        sa.Column(
            "github_connection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("github_connections.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "NOT is_private OR github_connection_id IS NOT NULL",
            name="ck_repositories_private_requires_connection",
        ),
        sa.UniqueConstraint("full_name", name="uq_repositories_full_name"),
    )

    op.create_table(
        "runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch", sa.String(length=128), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(*_RUN_STATE_VALUES, name="run_state", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "phase_scope",
            sa.String(length=32),
            server_default="foundation",
            nullable=False,
        ),
        sa.Column("base_commit_sha", sa.String(length=40), nullable=True),
        sa.Column("last_event_seq", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "resumed_from_checkpoint",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("clone_stats_json", json_type, nullable=True),
        sa.Column("inventory_summary_json", json_type, nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_runs_repository_created_at",
        "runs",
        ["repository_id", "created_at"],
    )
    op.create_index(
        "ix_runs_status_heartbeat_at",
        "runs",
        ["status", "heartbeat_at"],
    )

    op.create_table(
        "run_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("stage", sa.String(length=32), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("payload_json", json_type, nullable=True),
        sa.Column("is_terminal", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("run_id", "seq", name="uq_run_events_run_id_seq"),
    )
    op.create_index("ix_run_events_run_id_seq", "run_events", ["run_id", "seq"])


def downgrade() -> None:
    op.drop_index("ix_run_events_run_id_seq", table_name="run_events")
    op.drop_table("run_events")
    op.drop_index("ix_runs_status_heartbeat_at", table_name="runs")
    op.drop_index("ix_runs_repository_created_at", table_name="runs")
    op.drop_table("runs")
    op.drop_table("repositories")
    op.drop_table("github_connections")
    postgresql.ENUM(*_RUN_STATE_VALUES, name="run_state").drop(op.get_bind(), checkfirst=True)
