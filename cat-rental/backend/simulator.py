# simulator.py -- usage ticks, pings, scans. Owner: A. Build Spec S6.13.
# In-process, same repository the API uses (Addendum B S2.3) -- no separate service,
# no HTTP round trip, one process to start.

import random

import numpy as np
from sqlalchemy.orm import Session

import events as ev
from engine.plugins import get_active_rental, get_intent_for_rental
from models import Equipment, UsageLog

# Staged deviation for the demo's flagship beat (Build Spec S9 beat 7 / Addendum B 8b).
# EQX1001 is reused across the docs as the intent-deviation example -- same physical
# unit, a fresh live rental on top of its completed historical one from the seed data.
DEMO_UNDERUSED = {"EQX1001"}


def tick_usage(db: Session):
    now = ev.now()
    for eq in db.query(Equipment).filter(Equipment.status == "IN_USE").all():
        rental = get_active_rental(db, eq.id)
        if not rental:
            continue
        intent = get_intent_for_rental(db, rental.id)
        base = intent.expected_hours_day if intent else 6.0
        if eq.id in DEMO_UNDERUSED:
            actual = base * 0.19
        else:
            actual = base * random.uniform(0.85, 1.05)
        engine_hrs = round(max(0.0, float(np.random.normal(actual, 0.4))), 1)
        idle_hrs = round(max(0.0, 11 - engine_hrs + float(np.random.normal(0, 0.5))), 1)
        fuel = round(engine_hrs * random.uniform(3.5, 5.0), 1)   # Tier B-ish declared burn rate

        db.add(UsageLog(
            equipment_id=eq.id, rental_id=rental.id, date=now,
            engine_hours=engine_hrs, idle_hours=idle_hrs, fuel_liters=fuel,
            lat=eq.lat, lon=eq.lon,
        ))
        eq.total_engine_hours += engine_hrs
        ev.append(db, "EQUIPMENT", eq.id, ev.USAGE_LOGGED,
                  {"engine_hours": engine_hrs, "idle_hours": idle_hrs, "fuel_liters": fuel}, "SYSTEM")


def tick_locations(db: Session):
    now = ev.now()
    for eq in db.query(Equipment).filter(Equipment.status.in_(["IN_USE", "IN_TRANSIT"])).all():
        if eq.lat is None or eq.lon is None:
            continue
        eq.lat = eq.lat + random.uniform(-0.002, 0.002)
        eq.lon = eq.lon + random.uniform(-0.002, 0.002)
        eq.last_source_confirm_at = now
        eq.sources_seen_24h = min(3, eq.sources_seen_24h + 1)
        ev.append(db, "EQUIPMENT", eq.id, ev.LOCATION_PING, {"lat": eq.lat, "lon": eq.lon}, "SYSTEM")


def tick_scans(db: Session):
    for eq in db.query(Equipment).filter(Equipment.status.in_(["IN_USE", "IN_TRANSIT"])).all():
        if random.random() < 0.3:
            ev.append(db, "EQUIPMENT", eq.id, ev.CHECKPOINT_SCAN, {}, "SYSTEM")
            eq.sources_seen_24h = min(3, eq.sources_seen_24h + 1)


def tick(db: Session):
    tick_usage(db)
    tick_locations(db)
    tick_scans(db)
    db.commit()


def inject_loss(db: Session, equipment_id: str) -> bool:
    """POST /api/sim/inject/loss/{eq_id} -- teleport off-site, no check-out."""
    eq = db.get(Equipment, equipment_id)
    if not eq or eq.lat is None:
        return False
    eq.lat += 0.55   # ~60km
    eq.last_source_confirm_at = ev.now()
    ev.append(db, "EQUIPMENT", eq.id, ev.LOCATION_PING,
              {"lat": eq.lat, "lon": eq.lon, "injected": "loss"}, "SYSTEM")
    db.commit()
    return True


def inject_arrival(db: Session, equipment_id: str) -> bool:
    """POST /api/sim/inject/arrival/{eq_id} -- checkpoint scan, no check-in."""
    eq = db.get(Equipment, equipment_id)
    if not eq:
        return False
    ev.append(db, "EQUIPMENT", eq.id, ev.CHECKPOINT_SCAN, {"injected": "arrival"}, "SYSTEM")
    eq.sources_seen_24h = min(3, eq.sources_seen_24h + 1)
    db.commit()
    return True


def advance(db: Session, days: int):
    """POST /api/sim/advance?days=N -- fast-forward for overdue/forecast beats.
    Not a gimmick: it is how you demo a T-2 alert without waiting two days."""
    for _ in range(max(days, 0)):
        ev.advance_clock(1)
        tick(db)
    return ev.now()
