"""First schema, written as plain SQL so every rule can be read in one file."""

from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL = Path(__file__).parents[1] / "sql" / "0001_initial.sql"


def statements(sql: str) -> list[str]:
    """Split on semicolons, but not inside a $$ function body or a comment."""
    out, current, in_body = [], [], False
    for line in sql.splitlines():
        code = line.split("--", 1)[0].rstrip() if not in_body else line
        if not code.strip():
            continue
        if code.count("$$") % 2:
            in_body = not in_body
        current.append(code)
        if not in_body and code.endswith(";"):
            out.append("\n".join(current))
            current = []
    if current:
        raise ValueError(f"unfinished statement: {current[0]}")
    return out


def upgrade() -> None:
    for statement in statements(SQL.read_text(encoding="utf8")):
        op.get_bind().exec_driver_sql(statement) if not op.get_context().as_sql else op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Going back from the first migration would delete everything. Restore a backup instead."
    )
