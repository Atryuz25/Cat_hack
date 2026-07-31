# events.py -- append(), replay(), EventType. Owner: A.
# Append-only in code AND at the DB layer (db.enforce_append_only() installs the trigger).
# No UPDATE/DELETE path exists anywhere in this module, or anywhere else in the codebase.

from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import asc

from models import Event

# Simulated clock (Build Spec S6.13). /api/sim/advance moves this offset forward so
# the whole system -- overdue tiers, forecasts, trust decay -- agrees on "now"
# without waiting real time. In-process, single-worker: a module global is enough.
_SIM_OFFSET = timedelta(0)


def advance_clock(days: int) -> "datetime":
    global _SIM_OFFSET
    _SIM_OFFSET += timedelta(days=days)
    return now()

# Frozen event types (Build Spec S3).
REQUEST_RAISED = "REQUEST_RAISED"
REQUEST_VALIDATED = "REQUEST_VALIDATED"
ALLOCATED = "ALLOCATED"
DISPATCHED = "DISPATCHED"
LOCATION_PING = "LOCATION_PING"
CHECKPOINT_SCAN = "CHECKPOINT_SCAN"
CHECKED_IN = "CHECKED_IN"
INTENT_DECLARED = "INTENT_DECLARED"
CONDITION_LOGGED = "CONDITION_LOGGED"
USAGE_LOGGED = "USAGE_LOGGED"
CHECKED_OUT = "CHECKED_OUT"
FLAG_RAISED = "FLAG_RAISED"
FLAG_DISMISSED = "FLAG_DISMISSED"
FORECAST_MADE = "FORECAST_MADE"
FORECAST_ERROR = "FORECAST_ERROR"

# Auth events (Addendum B), kept in the same append-only log.
LOGIN_SUCCESS = "LOGIN_SUCCESS"
LOGIN_FAILED = "LOGIN_FAILED"


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None) + _SIM_OFFSET


def append(db: Session, entity_type: str, entity_id: str, event_type: str,
           payload: dict | None, actor_role: str, actor_id: int | None = None) -> Event:
    """The only way anything is written to the event log. Every caller supplies
    who did it (actor_role/actor_id) -- Addendum B S1.6, real audit trail."""
    ev = Event(
        entity_type=entity_type, entity_id=entity_id, event_type=event_type,
        payload=payload or {}, actor_role=actor_role, actor_id=actor_id,
        created_at=now(),
    )
    db.add(ev)
    db.flush()
    return ev


def replay(db: Session, entity_type: str, entity_id: str, before: datetime | None = None):
    """Ordered event history for one entity, optionally truncated at a point in time.
    This is what makes time-travel (GET /api/fleet/state?at=) and every duration-based
    detector (Build Spec S6.1: duration is a discriminating field) possible."""
    q = db.query(Event).filter(Event.entity_type == entity_type, Event.entity_id == entity_id)
    if before is not None:
        q = q.filter(Event.created_at <= before)
    return q.order_by(asc(Event.created_at), asc(Event.id)).all()


def all_events(db: Session, before: datetime | None = None):
    q = db.query(Event)
    if before is not None:
        q = q.filter(Event.created_at <= before)
    return q.order_by(asc(Event.created_at), asc(Event.id)).all()
