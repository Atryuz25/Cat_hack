# engine/util.py -- small shared helpers used by both detection (B) and decision (C)
# modules, so haversine and usage-aggregation logic exist exactly once.

from dataclasses import dataclass
from datetime import datetime
from math import radians, sin, cos, asin, sqrt

from sqlalchemy.orm import Session

from models import UsageLog, Rental


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    R = 6371
    p1, p2 = radians(lat1), radians(lat2)
    dp = radians(lat2 - lat1)
    dl = radians(lon2 - lon1)
    a = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * R * asin(sqrt(a))


@dataclass
class UsageStats:
    avg_engine: float
    avg_idle: float
    total_engine: float
    total_idle: float
    total_fuel: float
    n_days_logged: int


def get_usage_stats(db: Session, rental_id: int, before: datetime | None = None) -> UsageStats:
    q = db.query(UsageLog).filter(UsageLog.rental_id == rental_id)
    if before is not None:
        q = q.filter(UsageLog.date <= before)
    rows = q.all()
    if not rows:
        return UsageStats(0.0, 0.0, 0.0, 0.0, 0.0, 0)
    n = len(rows)
    total_engine = sum(r.engine_hours for r in rows)
    total_idle = sum(r.idle_hours for r in rows)
    total_fuel = sum(r.fuel_liters for r in rows)
    return UsageStats(
        avg_engine=total_engine / n, avg_idle=total_idle / n,
        total_engine=total_engine, total_idle=total_idle, total_fuel=total_fuel,
        n_days_logged=n,
    )


def days_elapsed(rental: Rental, today: datetime) -> int:
    if rental.check_in_at is None:
        return 0
    ref_today = today.replace(tzinfo=None) if today.tzinfo is not None else today
    ref_check_in = rental.check_in_at.replace(tzinfo=None) if rental.check_in_at.tzinfo is not None else rental.check_in_at
    ref_check_out = rental.check_out_at.replace(tzinfo=None) if (rental.check_out_at and rental.check_out_at.tzinfo is not None) else rental.check_out_at
    end = min(ref_today, ref_check_out) if ref_check_out else ref_today
    return max((end - ref_check_in).days, 0)


def utilisation(engine: float, idle: float) -> float:
    return engine / (engine + idle) if (engine + idle) else 0.0
