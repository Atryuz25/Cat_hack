# engine/service.py -- service alerts. Build Spec S6.7. Owner: B.
# Feeds C3's hard filter (recommend.py): a due-for-service unit is never recommended.

from config import SERVICE_INTERVAL_HOURS, SERVICE_WARN_HOURS
from models import Equipment


def service_hours_since(eq: Equipment) -> float:
    return max(eq.total_engine_hours - eq.last_service_hours, 0.0)


def is_service_due(eq: Equipment) -> bool:
    """The hard-filter predicate -- Build Spec S6.9 / S11 gotcha 4."""
    return service_hours_since(eq) >= SERVICE_INTERVAL_HOURS


def service_alert(eq: Equipment) -> dict | None:
    since = service_hours_since(eq)
    if since >= SERVICE_INTERVAL_HOURS:
        overdue_by = since - SERVICE_INTERVAL_HOURS
        return {
            "flag_type": "SERVICE_DUE", "severity": "HIGH",
            "diagnosis": f"Service overdue by {overdue_by:.0f}h.",
            "action": "Schedule service immediately",
            "exposure_inr": int(eq.day_rate_inr),   # one day of downtime risk
            "audience": "DEALER",
            "evidence": {"engine_hours_since_service": round(since, 1)},
        }
    if since >= SERVICE_INTERVAL_HOURS - SERVICE_WARN_HOURS:
        due_in = SERVICE_INTERVAL_HOURS - since
        return {
            "flag_type": "SERVICE_DUE", "severity": "LOW",
            "diagnosis": f"Service due in {due_in:.0f}h.",
            "action": "Schedule service soon",
            "exposure_inr": 0,
            "audience": "DEALER",
            "evidence": {"engine_hours_since_service": round(since, 1)},
        }
    return None
