"""Stage 1 audit report, plan revision and approval snapshot tables.

Revision ID: 0002_stage1_audit_plan_approval
Revises: 0001_initial_schema
Create Date: 2026-12-17 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_stage1_audit_plan_approval"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    op.create_table(
        "audit_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("base_commit_sha", sa.String(length=40), nullable=True),
        sa.Column("report_json", json_type, nullable=False),
        sa.Column("report_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "run_id",
            "report_hash",
            name="uq_audit_reports_run_id_report_hash",
        ),
    )

    op.create_table(
        "plan_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("target_python", sa.String(length=16), nullable=False),
        sa.Column(
            "audit_report_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audit_reports.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("plan_json", json_type, nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "run_id",
            "revision_number",
            name="uq_plan_revisions_run_id_revision_number",
        ),
    )
    op.create_index(
        "ix_plan_revisions_run_id_revision_number",
        "plan_revisions",
        ["run_id", "revision_number"],
    )

    op.create_table(
        "run_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_revision_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plan_revisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("plan_content_hash", sa.String(length=64), nullable=False),
        sa.Column("approver", sa.String(length=128), nullable=False),
        sa.Column("approved_item_ids", json_type, nullable=False),
        sa.Column("acknowledged_blockers", json_type, nullable=False),
        sa.Column("snapshot_json", json_type, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("plan_revision_id", name="uq_run_approvals_plan_revision_id"),
    )
    op.create_index(
        "ix_run_approvals_run_id_created_at",
        "run_approvals",
        ["run_id", "created_at"],
    )

    op.create_table(
        "run_commands",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("payload_json", json_type, nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('approve', 'replan')", name="ck_run_commands_kind"),
        sa.CheckConstraint(
            "status IN ('pending', 'consumed', 'failed')",
            name="ck_run_commands_status",
        ),
    )
    op.create_index(
        "ix_run_commands_run_id_status_created_at",
        "run_commands",
        ["run_id", "status", "created_at"],
    )
    op.create_index(
        "uq_run_commands_one_pending_per_run",
        "run_commands",
        ["run_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "doc_cache",
        sa.Column("cache_key", sa.String(length=512), primary_key=True, nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("package", sa.String(length=255), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=True),
        sa.Column("response_json", json_type, nullable=False),
        sa.Column("etag", sa.String(length=255), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_doc_cache_source_package_version",
        "doc_cache",
        ["source", "package", "version"],
    )
    op.create_index("ix_doc_cache_expires_at", "doc_cache", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_doc_cache_expires_at", table_name="doc_cache")
    op.drop_index("ix_doc_cache_source_package_version", table_name="doc_cache")
    op.drop_table("doc_cache")
    op.drop_index("uq_run_commands_one_pending_per_run", table_name="run_commands")
    op.drop_index("ix_run_commands_run_id_status_created_at", table_name="run_commands")
    op.drop_table("run_commands")
    op.drop_index("ix_run_approvals_run_id_created_at", table_name="run_approvals")
    op.drop_table("run_approvals")
    op.drop_index("ix_plan_revisions_run_id_revision_number", table_name="plan_revisions")
    op.drop_table("plan_revisions")
    op.drop_table("audit_reports")
