# engine/value.py -- Addendum A Gap 1 (CRITICAL, required outcome 3). Owner: C.
# Usage Logging's constraint is "the true value the asset is bringing to the table."
# Idle cost alone is the loss side. This is the earn side -- without it there is no
# "value," full stop.

from datetime import datetime

from config import JOB_OUTPUT_VALUE_INR_PER_HOUR, FUEL_RATE_INR_PER_L
from engine.util import UsageStats
from models import Equipment, Rental, Intent


def value_ledger(eq: Equipment, rental: Rental, intent: Intent | None,
                  usage: UsageStats, today: datetime) -> dict:
    """Live P&L for one asset. Every line is arithmetic a dealer can verify by hand."""
    today_naive = today.replace(tzinfo=None) if today.tzinfo is not None else today
    start = (rental.check_in_at.replace(tzinfo=None) if rental.check_in_at and rental.check_in_at.tzinfo is not None else rental.check_in_at) or today_naive
    end = (rental.check_out_at.replace(tzinfo=None) if rental.check_out_at and rental.check_out_at.tzinfo is not None else rental.check_out_at) or today_naive
    days = max((min(today_naive, end) - start).days, 1)

    revenue = days * eq.day_rate_inr
    job = intent.job_type if intent else "EXCAVATION"
    productive = usage.total_engine * JOB_OUTPUT_VALUE_INR_PER_HOUR.get(job, 3000)
    idle_cost = usage.total_idle * (eq.day_rate_inr / 24)
    fuel_cost = usage.total_fuel * FUEL_RATE_INR_PER_L

    return {
        "rental_days": days,
        "revenue_earned_inr": int(revenue),
        "productive_value_inr": int(productive),
        "idle_cost_inr": int(idle_cost),
        "fuel_cost_inr": int(fuel_cost),
        "net_contribution_inr": int(productive - idle_cost - fuel_cost),
        "utilisation": round(
            usage.total_engine / max(usage.total_engine + usage.total_idle, 1e-9), 2
        ),
    }
