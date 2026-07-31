# db.py -- engine, SessionLocal, get_db.
# PostgreSQL is the primary database (Addendum B S2.1/S2.2). SQLite is a fallback
# for local dev when Docker is unavailable -- switch via DATABASE_URL in .env.

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base

# Load .env from the project root (one level up from backend/).
# This is the single point of .env loading -- every other module imports from db.
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://rental_app:devpassword@localhost:5432/rental")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)

# SQLite fallback: enable foreign keys (off by default in SQLite).
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_fk_pragma(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def enforce_append_only():
    """Addendum B S1.5 -- events is append-only, enforced by the database, not a convention.
    PostgreSQL: trigger function + triggers + REVOKE (defence in depth).
    SQLite fallback: trigger only (no role system to revoke from).

    This function is idempotent -- safe to call on every startup as defence-in-depth
    alongside the Alembic migration that carries the same logic."""
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("""
                CREATE OR REPLACE FUNCTION reject_event_mutation() RETURNS trigger AS $$
                BEGIN
                  RAISE EXCEPTION 'events is append-only: % rejected on event %', TG_OP, OLD.id;
                END; $$ LANGUAGE plpgsql;
            """))
            conn.execute(text("DROP TRIGGER IF EXISTS events_no_update ON events;"))
            conn.execute(text("""
                CREATE TRIGGER events_no_update BEFORE UPDATE ON events
                  FOR EACH ROW EXECUTE FUNCTION reject_event_mutation();
            """))
            conn.execute(text("DROP TRIGGER IF EXISTS events_no_delete ON events;"))
            conn.execute(text("""
                CREATE TRIGGER events_no_delete BEFORE DELETE ON events
                  FOR EACH ROW EXECUTE FUNCTION reject_event_mutation();
            """))
            # Defence in depth (Addendum B S1.5): the app role cannot mutate
            # even if a trigger were dropped.
            try:
                conn.execute(text("REVOKE UPDATE, DELETE ON events FROM rental_app;"))
            except Exception:
                pass  # REVOKE may fail if running as superuser or role doesn't exist
        elif engine.dialect.name == "sqlite":
            conn.execute(text("DROP TRIGGER IF EXISTS events_no_update;"))
            conn.execute(text("""
                CREATE TRIGGER events_no_update BEFORE UPDATE ON events
                BEGIN
                  SELECT RAISE(ABORT, 'events is append-only: UPDATE rejected');
                END;
            """))
            conn.execute(text("DROP TRIGGER IF EXISTS events_no_delete;"))
            conn.execute(text("""
                CREATE TRIGGER events_no_delete BEFORE DELETE ON events
                BEGIN
                  SELECT RAISE(ABORT, 'events is append-only: DELETE rejected');
                END;
            """))
