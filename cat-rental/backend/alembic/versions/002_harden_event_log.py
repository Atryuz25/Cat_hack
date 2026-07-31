"""harden event log

Revision ID: 002
Revises: 001
Create Date: 2026-07-30 00:00:01.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '002'
down_revision: Union[str, None] = '001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name

    if dialect_name == "postgresql":
        # Create function to reject UPDATE/DELETE mutations
        op.execute(sa.text("""
            CREATE OR REPLACE FUNCTION reject_event_mutation() RETURNS trigger AS $$
            BEGIN
              RAISE EXCEPTION 'events is append-only: % rejected on event %', TG_OP, OLD.id;
            END; $$ LANGUAGE plpgsql;
        """))

        # Create UPDATE trigger
        op.execute(sa.text("""
            CREATE TRIGGER events_no_update BEFORE UPDATE ON events
              FOR EACH ROW EXECUTE FUNCTION reject_event_mutation();
        """))

        # Create DELETE trigger
        op.execute(sa.text("""
            CREATE TRIGGER events_no_delete BEFORE DELETE ON events
              FOR EACH ROW EXECUTE FUNCTION reject_event_mutation();
        """))

        # Defence in depth: Revoke permissions from app role
        # Using try-except or executing directly. We try to execute, and if it fails
        # (e.g. role doesn't exist, which happens in basic local environments), we catch it or let it pass.
        try:
            op.execute(sa.text("REVOKE UPDATE, DELETE ON events FROM rental_app;"))
        except Exception:
            pass

    elif dialect_name == "sqlite":
        # SQLite trigger for UPDATE
        op.execute(sa.text("""
            CREATE TRIGGER events_no_update BEFORE UPDATE ON events
            BEGIN
              SELECT RAISE(ABORT, 'events is append-only: UPDATE rejected');
            END;
        """))

        # SQLite trigger for DELETE
        op.execute(sa.text("""
            CREATE TRIGGER events_no_delete BEFORE DELETE ON events
            BEGIN
              SELECT RAISE(ABORT, 'events is append-only: DELETE rejected');
            END;
        """))


def downgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name

    if dialect_name == "postgresql":
        op.execute(sa.text("DROP TRIGGER IF EXISTS events_no_update ON events;"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS events_no_delete ON events;"))
        op.execute(sa.text("DROP FUNCTION IF EXISTS reject_event_mutation();"))
        try:
            op.execute(sa.text("GRANT UPDATE, DELETE ON events TO rental_app;"))
        except Exception:
            pass

    elif dialect_name == "sqlite":
        op.execute(sa.text("DROP TRIGGER IF EXISTS events_no_update;"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS events_no_delete;"))
