"""First schema, written as plain SQL so every rule can be read in one file."""

from pathlib import Path

from alembic import op

from app.core.sqlfile import statements

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL = Path(__file__).parents[1] / "sql" / "0001_initial.sql"


def upgrade() -> None:
    for statement in statements(SQL.read_text(encoding="utf8")):
        op.get_bind().exec_driver_sql(statement) if not op.get_context().as_sql else op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Going back from the first migration would delete everything. Restore a backup instead."
    )
