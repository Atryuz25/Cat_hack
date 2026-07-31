# engine/intent.py -- Detection Layer 2: intent deviation. Build Spec S6.2. Owner: B.
# This is the feature. No threshold to defend -- the number came from the customer.

from config import MIN_DAYS_BEFORE_FLAG, INTENT_DEVIATION_FLAG
from engine.util import UsageStats
from models import Equipment, Rental, Intent, SystemConfig
from db import SessionLocal


def intent_deviation(intent: Intent | None, usage: UsageStats, days: int) -> float | None:
    """1 - (actual / declared). None if there's nothing to measure against yet."""
    if not intent or intent.job_type == "STANDBY":
        return None
    if days < MIN_DAYS_BEFORE_FLAG:
        return None
    if intent.expected_hours_day <= 0:
        return None
    return 1 - (usage.avg_engine / intent.expected_hours_day)


def evaluate(eq: Equipment, rental: Rental, intent: Intent | None,
             usage: UsageStats, days: int) -> dict | None:
    dev = intent_deviation(intent, usage, days)
    
    with SessionLocal() as db:
        config = db.query(SystemConfig).filter(SystemConfig.key == "USAGE_DEV_THRESHOLD").first()
        threshold = config.value_float if config else INTENT_DEVIATION_FLAG
        
    if dev is None or dev < threshold:
        return None
    exposure = usage.total_idle * (eq.day_rate_inr / 24)
    return {
        "flag_type": "INTENT_DEVIATION",
        "severity": "HIGH",
        "diagnosis": (
            f"Declared {intent.expected_hours_day} hrs/day at check-in. "
            f"Running {usage.avg_engine:.1f}. {dev:.0%} below declared need."
        ),
        "action": "Reallocate, or confirm with the customer whether the unit is still required",
        "exposure_inr": int(exposure),
        "evidence": {
            "declared": intent.expected_hours_day, "actual": round(usage.avg_engine, 1),
            "days": days, "idle_hours_total": round(usage.total_idle, 1),
            "deviation": round(dev, 2),
        },
    }
