"""Login tokens that were replaced after a lost reply are kept, so that using one later is noticed."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE refresh_tokens ADD COLUMN replaced_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE refresh_tokens DROP COLUMN replaced_at")
