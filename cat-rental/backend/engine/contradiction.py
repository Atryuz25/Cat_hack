# engine/contradiction.py -- Detection Layer 3: cross-source contradiction.
# Build Spec S6.3. Owner: B.
# Each of these needs two sources. None is derivable from one. That is the answer
# to "what did you engineer?"

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

import events as ev
from engine.util import haversine_km
from models import Equipment, Rental, Site, UsageLog

ARRIVED_UNCONFIRMED_WINDOW_HOURS = 6


def check_possible_loss(eq: Equipment, rental: Rental | None, site: Site | None) -> dict | None:
    """1. POSSIBLE_LOSS -- the demo's money shot."""
    if not (rental and not rental.check_out_at and site and eq.lat is not None and eq.lon is not None):
        return None
    d = haversine_km(eq.lat, eq.lon, site.lat, site.lon)
    if d <= site.radius_km * 2:
        return None
    exposure = eq.day_rate_inr * 3   # 3 days assumed to locate
    return {
        "flag_type": "POSSIBLE_LOSS", "severity": "CRITICAL",
        "diagnosis": (
            f"Location shows the machine {d:.0f} km from its assigned site, "
            f"but no check-out has been logged."
        ),
        "action": "Contact site manager and confirm the machine's whereabouts",
        "exposure_inr": int(exposure),
        "audience": "BOTH",
        "evidence": {"distance_km": round(d, 1), "site_radius_km": site.radius_km},
    }


def check_arrived_unconfirmed(db: Session, eq: Equipment, now: datetime) -> dict | None:
    """2. ARRIVED_UNCONFIRMED -- the most common form of 'lost'."""
    history = ev.replay(db, "EQUIPMENT", eq.id, before=now)
    last_scan = next((e for e in reversed(history) if e.event_type == ev.CHECKPOINT_SCAN), None)
    if last_scan is None:
        return None
    hours_since_scan = (now - last_scan.created_at).total_seconds() / 3600.0
    if hours_since_scan < ARRIVED_UNCONFIRMED_WINDOW_HOURS:
        return None
    checked_in_since = any(
        e.event_type == ev.CHECKED_IN and e.created_at > last_scan.created_at for e in history
    )
    if checked_in_since:
        return None
    return {
        "flag_type": "ARRIVED_UNCONFIRMED", "severity": "HIGH",
        "diagnosis": (
            f"Automated scan confirmed arrival {hours_since_scan:.0f}h ago. "
            f"No human check-in logged."
        ),
        "action": "Site manager must confirm and assign an operator",
        "exposure_inr": int((hours_since_scan / 24) * eq.day_rate_inr),
        "audience": "BOTH",
        "evidence": {"hours_since_scan": round(hours_since_scan, 1)},
    }


def check_returned_but_running(eq: Equipment, rental: Rental, db: Session) -> dict | None:
    """3. RETURNED_BUT_RUNNING."""
    if not rental.check_out_at:
        return None
    latest = (
        db.query(UsageLog)
        .filter(UsageLog.rental_id == rental.id)
        .order_by(UsageLog.date.desc())
        .first()
    )
    if not latest or latest.date <= rental.check_out_at:
        return None
    return {
        "flag_type": "RETURNED_BUT_RUNNING", "severity": "HIGH",
        "diagnosis": "Return recorded, but usage is still being reported.",
        "action": "Verify the return and correct billing",
        "exposure_inr": int(eq.day_rate_inr),
        "audience": "DEALER",
        "evidence": {"check_out_at": rental.check_out_at.isoformat(), "latest_usage_date": latest.date.isoformat()},
    }


def check_transit_breach(eq: Equipment, rental: Rental, now: datetime) -> dict | None:
    """4. TRANSIT_BREACH (A detects the state, B raises the flag)."""
    if eq.status != "IN_TRANSIT" or not rental or not rental.expected_arrival_by:
        return None
    if now <= rental.expected_arrival_by:
        return None
    hours_late = (now - rental.expected_arrival_by).total_seconds() / 3600.0
    dispatched_hours_ago = (
        (now - rental.dispatched_at).total_seconds() / 3600.0 if rental.dispatched_at else hours_late
    )
    window_hours = (
        (rental.expected_arrival_by - rental.dispatched_at).total_seconds() / 3600.0
        if rental.dispatched_at else 0
    )
    return {
        "flag_type": "TRANSIT_BREACH", "severity": "CRITICAL",
        "diagnosis": (
            f"Dispatched {dispatched_hours_ago:.0f}h ago, expected within {window_hours:.0f}h, "
            f"arrival not confirmed."
        ),
        "action": "Contact operator and confirm current location",
        "exposure_inr": int((hours_late / 24) * eq.day_rate_inr),
        "audience": "BOTH",
        "evidence": {"hours_late": round(hours_late, 1)},
    }
