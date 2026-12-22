"""A second selfie with the head turned, and which phone an account was used on."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE sites ADD COLUMN head_turn boolean NOT NULL DEFAULT false")
    # Made by the app when it is installed. The same value under two employee IDs = one phone for two people
    op.execute("ALTER TABLE devices ADD COLUMN install_id text NOT NULL DEFAULT ''")
    op.execute("CREATE INDEX ix_devices_install ON devices (install_id) WHERE install_id <> ''")
    # For everything that looks at all people over some weeks
    op.execute("CREATE INDEX ix_punches_day ON punches (work_day)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_punches_day")
    op.execute("ALTER TABLE devices DROP COLUMN install_id")
    op.execute("ALTER TABLE sites DROP COLUMN head_turn")
