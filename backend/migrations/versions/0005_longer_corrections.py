"""A correction may be as long as the longest shift setting allows (24 hours at most). It was fixed at 16."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _limit(hours: int) -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    # The first version of this rule had no name of its own, so it is found by what it says
    op.execute(
        """
        DO $$
        DECLARE rule text;
        BEGIN
          SELECT conname INTO STRICT rule FROM pg_constraint
          WHERE conrelid = 'corrections'::regclass AND contype = 'c'
            AND pg_get_constraintdef(oid) LIKE '%asked_out <= (asked_in +%';
          EXECUTE format('ALTER TABLE corrections DROP CONSTRAINT %I', rule);
        END $$
        """
    )
    op.execute(
        "ALTER TABLE corrections ADD CONSTRAINT corrections_length_check "
        f"CHECK (asked_out > asked_in AND asked_out <= asked_in + interval '{hours} hours')"
    )


def upgrade() -> None:
    _limit(24)


def downgrade() -> None:
    _limit(16)  # stops by itself if a longer correction exists
