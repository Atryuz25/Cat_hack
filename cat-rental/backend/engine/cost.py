# engine/cost.py -- Build Spec S6.5. Owner: B.
# Every flag's exposure_inr traces to one of these lines. Nothing here is stored;
# it is computed fresh every time a flag is raised or the dashboard is read.

from datetime import datetime
from sqlalchemy import func
from sqlalchemy.orm import Session

from config import WAIT_COST_PER_DAY_INR
from models import Flag


def idle_cost_inr(total_idle_hours: float, day_rate_inr: int) -> int:
    return int(total_idle_hours * (day_rate_inr / 24))


def overdue_cost_inr(days_past_return: int, day_rate_inr: int) -> int:
    return int(max(days_past_return, 0) * day_rate_inr)


def unaccounted_cost_inr(days_since_last_confirm: float, day_rate_inr: int) -> int:
    return int(max(days_since_last_confirm, 0) * day_rate_inr)


def opportunity_cost_inr(wait_days_at_matched_site: int) -> int:
    return int(max(wait_days_at_matched_site, 0) * WAIT_COST_PER_DAY_INR)


def fleet_exposure(db: Session) -> dict:
    """The dashboard headline: sum(exposure_inr of OPEN flags)."""
    rows = db.query(Flag.flag_type, func.sum(Flag.exposure_inr), func.count(Flag.id)) \
        .filter(Flag.status == "OPEN").group_by(Flag.flag_type).all()
    by_type = {ftype: int(total or 0) for ftype, total, _ in rows}
    total = sum(by_type.values())
    count = sum(c for _, _, c in rows)
    return {"total_inr": int(total), "by_type": by_type, "count": int(count)}
