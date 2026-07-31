# engine/overdue.py -- tiered alerts + overrun prediction. Build Spec S6.6. Owner: B.
# The load-bearing words are "well before" (master doc S5.5): an alert on the due
# date is a notification, ahead of it is a decision window.

from datetime import datetime

from sqlalchemy.orm import Session

from config import OVERRUN_MARGIN
from engine.util import UsageStats
from models import Equipment, Rental, Intent, Flag


def overdue_tier(rental: Rental, now: datetime, day_rate_inr: int) -> dict | None:
    if not rental.expected_return_at or rental.check_out_at:
        return None
    days_left = (rental.expected_return_at - now).days

    if days_left < 0:
        return {
            "tier": "OVERDUE", "audience": "DEALER",
            "message": f"{-days_left} day(s) overdue. Billing implication: extension or recovery.",
            "exposure_inr": int(-days_left * day_rate_inr),
        }
    if days_left == 0:
        return {"tier": "T-0", "audience": "BOTH", "message": "Rental window closes today.", "exposure_inr": 0}
    if days_left <= 2:
        return {
            "tier": "T-2", "audience": "BOTH",
            "message": "Action required: extend, return or reallocate.", "exposure_inr": 0,
        }
    if days_left <= 7:
        return {
            "tier": "T-7", "audience": "SITE_MANAGER",
            "message": "Returning on schedule?", "exposure_inr": 0,
        }
    return None


def predicted_overrun(eq: Equipment, rental: Rental, intent: Intent | None,
                       usage: UsageStats) -> dict | None:
    """Fires long before any of the tiers above -- usage trajectory vs. declared
    intent vs. contracted duration."""
    if not intent or intent.job_type == "STANDBY" or usage.avg_engine <= 0:
        return None
    if not rental.check_in_at or not rental.expected_return_at:
        return None
    contracted_days = (rental.expected_return_at - rental.check_in_at).days
    if contracted_days <= 0:
        return None

    declared_total = intent.expected_hours_day * intent.expected_days
    days_needed = declared_total / usage.avg_engine
    if days_needed <= contracted_days * OVERRUN_MARGIN:
        return None

    overrun_days = days_needed - contracted_days
    return {
        "flag_type": "PREDICTED_OVERRUN", "severity": "HIGH",
        "diagnosis": (
            f"At the current pace this job needs ~{days_needed:.0f} days against "
            f"{contracted_days} contracted. Overrun likely."
        ),
        "action": "Pre-negotiate an extension now",
        "exposure_inr": int(overrun_days * eq.day_rate_inr),
        "audience": "DEALER",
        "evidence": {
            "days_needed": round(days_needed, 1), "contracted_days": contracted_days,
            "avg_engine_hrs_day": round(usage.avg_engine, 1),
        },
    }


def fleet_alerts(db: Session, now: datetime, site_ids: list[str] | None = None) -> list[dict]:
    """GET /api/alerts -- live tiered overdue alerts (computed, not stored) plus any
    open PREDICTED_OVERRUN flags already raised by the sweep."""
    out = []
    q = db.query(Rental).filter(Rental.check_out_at.is_(None), Rental.expected_return_at.isnot(None))
    if site_ids is not None:
        q = q.filter(Rental.site_id.in_(site_ids))
    for rental in q.all():
        tier = overdue_tier(rental, now, rental.day_rate_inr)
        if tier:
            out.append({"equipment_id": rental.equipment_id, **tier})

    fq = db.query(Flag).filter(Flag.flag_type == "PREDICTED_OVERRUN", Flag.status == "OPEN")
    for f in fq.all():
        out.append({
            "equipment_id": f.equipment_id, "tier": "PREDICTED_OVERRUN",
            "audience": f.audience, "message": f.diagnosis, "exposure_inr": f.exposure_inr,
        })
    return out
