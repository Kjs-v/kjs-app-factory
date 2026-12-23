"""Leave: types, balances, requests with two approvals. Messages get the facts for translation."""

from pathlib import Path

from alembic import op

from app.core.sqlfile import statements

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SQL = Path(__file__).parents[1] / "sql"


def _run(name: str) -> None:
    for statement in statements((SQL / name).read_text(encoding="utf8")):
        op.get_bind().exec_driver_sql(statement) if not op.get_context().as_sql else op.execute(statement)


def upgrade() -> None:
    _run("0002_leave.sql")


def downgrade() -> None:
    # Only while nobody has used it: a filled leave table stops the way back, so no data is lost
    _run("0002_leave_down.sql")
