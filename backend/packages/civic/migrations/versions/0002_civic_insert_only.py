"""insert-only audit and history tables; no runtime writes on alembic_version (P6-04, QA 5.3)

Revision ID: 0002_civic_insert_only
Revises: 0001_civic_initial
Create Date: 2026-12-13

``civic_svc`` (civic service + worker.civic) keeps SELECT and INSERT on the insert-only tables of
``docs/project/architecture.md`` §4, and only SELECT on ``alembic_version``. The admin login that
runs the migrations owns the tables and is not affected.

infra/postgres/init grants SELECT, INSERT, UPDATE, DELETE and never TRUNCATE: TRUNCATE is named in
the REVOKE so the rule is complete, and the downgrade does not grant it.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002_civic_insert_only"
down_revision: str | None = "0001_civic_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LOGIN = "civic_svc"
INSERT_ONLY = "civic.audit_log, civic.ticket_status_history"
VERSION_TABLE = "civic.alembic_version"


def upgrade() -> None:
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {INSERT_ONLY} FROM {LOGIN}")
    op.execute(f"REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON {VERSION_TABLE} FROM {LOGIN}")


def downgrade() -> None:
    op.execute(f"GRANT INSERT, UPDATE, DELETE ON {VERSION_TABLE} TO {LOGIN}")
    op.execute(f"GRANT UPDATE, DELETE ON {INSERT_ONLY} TO {LOGIN}")
