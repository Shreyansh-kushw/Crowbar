"""Offline persistence tests for Stage 1 audit/plan/approval models and migration 0002."""

from __future__ import annotations

import importlib.util
from io import StringIO
from pathlib import Path
from types import ModuleType

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from crowbar.db.models import (
    AuditReport,
    Base,
    DocCache,
    PlanRevision,
    RunApproval,
    RunCommand,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATION_0002_PATH = BACKEND_DIR / "alembic" / "versions" / "0002_stage1_audit_plan_approval.py"


def _load_migration(path: Path = MIGRATION_0002_PATH) -> ModuleType:
    spec = importlib.util.spec_from_file_location("crowbar_migration_0002", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _render_migration_sql(direction: str) -> str:
    """Render migration SQL offline for the PostgreSQL dialect."""
    module = _load_migration()
    buffer = StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql",
        opts={
            "as_sql": True,
            "literal_binds": True,
            "output_buffer": buffer,
        },
    )
    with Operations.context(context):
        if direction == "upgrade":
            module.upgrade()
        elif direction == "downgrade":
            module.downgrade()
        else:  # pragma: no cover - guard
            raise ValueError(f"Unknown direction: {direction}")
    return buffer.getvalue()


def test_audit_plan_approval_models_exist_with_columns() -> None:
    """ORM models expose the Stage 1 audit/plan/approval table contracts."""
    assert AuditReport.__tablename__ == "audit_reports"
    assert PlanRevision.__tablename__ == "plan_revisions"
    assert RunApproval.__tablename__ == "run_approvals"

    audit_reports = Base.metadata.tables["audit_reports"]
    assert set(audit_reports.columns.keys()) == {
        "id",
        "run_id",
        "base_commit_sha",
        "report_json",
        "report_hash",
        "created_at",
    }
    assert audit_reports.c.run_id.nullable is False
    assert audit_reports.c.base_commit_sha.nullable is True
    assert audit_reports.c.report_json.nullable is False
    assert audit_reports.c.report_hash.nullable is False

    plan_revisions = Base.metadata.tables["plan_revisions"]
    assert set(plan_revisions.columns.keys()) == {
        "id",
        "run_id",
        "revision_number",
        "target_python",
        "audit_report_id",
        "plan_json",
        "content_hash",
        "created_at",
    }
    assert plan_revisions.c.audit_report_id.nullable is False
    assert plan_revisions.c.target_python.nullable is False

    run_approvals = Base.metadata.tables["run_approvals"]
    assert set(run_approvals.columns.keys()) == {
        "id",
        "run_id",
        "plan_revision_id",
        "plan_content_hash",
        "approver",
        "approved_item_ids",
        "acknowledged_blockers",
        "snapshot_json",
        "created_at",
    }
    for column_name in (
        "plan_content_hash",
        "approver",
        "approved_item_ids",
        "acknowledged_blockers",
        "snapshot_json",
    ):
        assert run_approvals.c[column_name].nullable is False


def test_audit_plan_approval_models_compile_postgresql_ddl() -> None:
    """PostgreSQL DDL for the three models carries JSONB, cascades and unique constraints."""
    dialect = postgresql.dialect()

    audit_ddl = str(CreateTable(Base.metadata.tables["audit_reports"]).compile(dialect=dialect))
    assert "CREATE TABLE audit_reports" in audit_ddl
    assert "report_json JSONB NOT NULL" in audit_ddl
    assert "FOREIGN KEY(run_id) REFERENCES runs (id) ON DELETE CASCADE" in audit_ddl
    assert "CONSTRAINT uq_audit_reports_run_id_report_hash UNIQUE (run_id, report_hash)" in (
        audit_ddl
    )

    plan_ddl = str(CreateTable(Base.metadata.tables["plan_revisions"]).compile(dialect=dialect))
    assert "CREATE TABLE plan_revisions" in plan_ddl
    assert "plan_json JSONB NOT NULL" in plan_ddl
    assert "FOREIGN KEY(run_id) REFERENCES runs (id) ON DELETE CASCADE" in plan_ddl
    assert "FOREIGN KEY(audit_report_id) REFERENCES audit_reports (id) ON DELETE CASCADE" in (
        plan_ddl
    )
    assert (
        "CONSTRAINT uq_plan_revisions_run_id_revision_number UNIQUE (run_id, revision_number)"
        in (plan_ddl)
    )

    approval_ddl = str(CreateTable(Base.metadata.tables["run_approvals"]).compile(dialect=dialect))
    assert "CREATE TABLE run_approvals" in approval_ddl
    assert "snapshot_json JSONB NOT NULL" in approval_ddl
    assert "FOREIGN KEY(run_id) REFERENCES runs (id) ON DELETE CASCADE" in approval_ddl
    assert "FOREIGN KEY(plan_revision_id) REFERENCES plan_revisions (id) ON DELETE CASCADE" in (
        approval_ddl
    )
    assert "CONSTRAINT uq_run_approvals_plan_revision_id UNIQUE (plan_revision_id)" in approval_ddl

    plan_indexes = {index.name for index in Base.metadata.tables["plan_revisions"].indexes}
    assert "ix_plan_revisions_run_id_revision_number" in plan_indexes
    approval_indexes = {index.name for index in Base.metadata.tables["run_approvals"].indexes}
    assert "ix_run_approvals_run_id_created_at" in approval_indexes


def test_migration_0002_revision_metadata() -> None:
    """Migration links to the initial schema revision."""
    module = _load_migration()
    assert module.revision == "0002_stage1_audit_plan_approval"
    assert module.down_revision == "0001_initial_schema"


def test_run_command_model_ddl_and_partial_unique_index() -> None:
    """RunCommand carries check constraints, CASCADE FK and a partial unique index."""
    assert RunCommand.__tablename__ == "run_commands"
    table = Base.metadata.tables["run_commands"]
    assert set(table.columns.keys()) == {
        "id",
        "run_id",
        "kind",
        "payload_json",
        "status",
        "created_at",
        "consumed_at",
    }
    assert table.c.kind.nullable is False
    assert table.c.status.nullable is False
    assert table.c.consumed_at.nullable is True
    assert table.c.status.server_default is not None

    dialect = postgresql.dialect()
    ddl = str(CreateTable(table).compile(dialect=dialect))
    assert "CREATE TABLE run_commands" in ddl
    assert "payload_json JSONB NOT NULL" in ddl
    assert "FOREIGN KEY(run_id) REFERENCES runs (id) ON DELETE CASCADE" in ddl
    assert "CONSTRAINT ck_run_commands_kind CHECK (kind IN ('approve', 'replan'))" in ddl
    assert (
        "CONSTRAINT ck_run_commands_status CHECK (status IN ('pending', 'consumed', 'failed'))"
        in ddl
    )
    assert "DEFAULT 'pending'" in ddl

    indexes = {index.name: index for index in table.indexes}
    assert "ix_run_commands_run_id_status_created_at" in indexes
    assert [
        column.name for column in indexes["ix_run_commands_run_id_status_created_at"].columns
    ] == [
        "run_id",
        "status",
        "created_at",
    ]

    pending_index = indexes["uq_run_commands_one_pending_per_run"]
    assert pending_index.unique is True
    assert pending_index.dialect_options["postgresql"]["where"] is not None
    pending_index_ddl = str(CreateIndex(pending_index).compile(dialect=dialect))
    assert "CREATE UNIQUE INDEX uq_run_commands_one_pending_per_run" in pending_index_ddl
    assert "ON run_commands (run_id)" in pending_index_ddl
    assert "WHERE status = 'pending'" in pending_index_ddl


def test_doc_cache_model_ddl() -> None:
    """DocCache stores TTL-cached responses keyed by cache_key with TTL indexes."""
    assert DocCache.__tablename__ == "doc_cache"
    table = Base.metadata.tables["doc_cache"]
    assert set(table.columns.keys()) == {
        "cache_key",
        "source",
        "package",
        "version",
        "response_json",
        "etag",
        "fetched_at",
        "expires_at",
    }
    assert table.c.cache_key.primary_key is True
    assert table.c.cache_key.type.length == 512
    assert table.c.version.nullable is True
    assert table.c.etag.nullable is True
    assert table.c.expires_at.nullable is False
    assert table.c.response_json.nullable is False

    dialect = postgresql.dialect()
    ddl = str(CreateTable(table).compile(dialect=dialect))
    assert "CREATE TABLE doc_cache" in ddl
    assert "cache_key VARCHAR(512) NOT NULL" in ddl
    assert "response_json JSONB NOT NULL" in ddl
    assert "fetched_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL" in ddl
    assert "expires_at TIMESTAMP WITH TIME ZONE NOT NULL" in ddl
    assert "PRIMARY KEY (cache_key)" in ddl

    indexes = {index.name: index for index in table.indexes}
    assert "ix_doc_cache_source_package_version" in indexes
    assert [column.name for column in indexes["ix_doc_cache_source_package_version"].columns] == [
        "source",
        "package",
        "version",
    ]
    assert "ix_doc_cache_expires_at" in indexes
    assert [column.name for column in indexes["ix_doc_cache_expires_at"].columns] == ["expires_at"]


def test_migration_0002_offline_upgrade_sql() -> None:
    """Offline upgrade SQL creates all five tables, constraints and indexes."""
    sql = _render_migration_sql("upgrade")
    for table_name in (
        "audit_reports",
        "plan_revisions",
        "run_approvals",
        "run_commands",
        "doc_cache",
    ):
        assert f"CREATE TABLE {table_name}" in sql
    assert "uq_audit_reports_run_id_report_hash" in sql
    assert "uq_plan_revisions_run_id_revision_number" in sql
    assert "uq_run_approvals_plan_revision_id" in sql
    assert "ix_plan_revisions_run_id_revision_number" in sql
    assert "ix_run_approvals_run_id_created_at" in sql
    assert "ck_run_commands_kind" in sql
    assert "ck_run_commands_status" in sql
    assert "ix_run_commands_run_id_status_created_at" in sql
    assert "CREATE UNIQUE INDEX uq_run_commands_one_pending_per_run" in sql
    assert "WHERE status = 'pending'" in sql
    assert "ix_doc_cache_source_package_version" in sql
    assert "ix_doc_cache_expires_at" in sql
    assert "ON DELETE CASCADE" in sql
    assert "JSONB" in sql

    for checkpoint_table in (
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
        "checkpoint_migrations",
    ):
        assert checkpoint_table not in sql


def test_migration_0002_offline_downgrade_order_and_table_exclusion() -> None:
    """Downgrade drops indexes before tables in reverse dependency order."""
    sql = _render_migration_sql("downgrade")

    drop_positions = {
        table: sql.index(f"DROP TABLE {table}")
        for table in (
            "doc_cache",
            "run_commands",
            "run_approvals",
            "plan_revisions",
            "audit_reports",
        )
    }
    assert drop_positions["doc_cache"] < drop_positions["run_commands"]
    assert drop_positions["run_commands"] < drop_positions["run_approvals"]
    assert drop_positions["run_approvals"] < drop_positions["plan_revisions"]
    assert drop_positions["plan_revisions"] < drop_positions["audit_reports"]

    approval_index_pos = sql.index("DROP INDEX ix_run_approvals_run_id_created_at")
    plan_index_pos = sql.index("DROP INDEX ix_plan_revisions_run_id_revision_number")
    command_index_pos = sql.index("DROP INDEX ix_run_commands_run_id_status_created_at")
    pending_index_pos = sql.index("DROP INDEX uq_run_commands_one_pending_per_run")
    cache_version_index_pos = sql.index("DROP INDEX ix_doc_cache_source_package_version")
    cache_expires_index_pos = sql.index("DROP INDEX ix_doc_cache_expires_at")
    assert approval_index_pos < drop_positions["run_approvals"]
    assert plan_index_pos < drop_positions["plan_revisions"]
    assert command_index_pos < drop_positions["run_commands"]
    assert pending_index_pos < drop_positions["run_commands"]
    assert cache_version_index_pos < drop_positions["doc_cache"]
    assert cache_expires_index_pos < drop_positions["doc_cache"]

    for checkpoint_table in (
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
        "checkpoint_migrations",
    ):
        assert checkpoint_table not in sql


def test_all_five_stage1_models_in_metadata_and_ddl() -> None:
    """All five Stage 1 tables exist in ORM metadata and compile offline."""
    expected_tables = {
        "audit_reports",
        "plan_revisions",
        "run_approvals",
        "run_commands",
        "doc_cache",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))

    dialect = postgresql.dialect()
    for table in expected_tables:
        ddl = str(CreateTable(Base.metadata.tables[table]).compile(dialect=dialect))
        assert f"CREATE TABLE {table}" in ddl
        for checkpoint_table in (
            "checkpoints",
            "checkpoint_blobs",
            "checkpoint_writes",
            "checkpoint_migrations",
        ):
            assert checkpoint_table not in ddl
