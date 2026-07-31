# engine/plugins.py -- DetectorPlugin base + REGISTRY. Build Spec S6.6 / master doc S6.6.
# "create application then use plugins." Core owns the sweep loop; every detection
# rule registers here without touching the core. Owner: B.

from abc import ABC, abstractmethod
from datetime import datetime

import pandas as pd
from sqlalchemy.orm import Session

import events as ev
from engine import cost, overdue, service, signatures
from engine.contradiction import (
    check_arrived_unconfirmed, check_possible_loss, check_returned_but_running,
    check_transit_breach,
)
from engine.intent import evaluate as evaluate_intent_deviation
from engine.trust import compute_trust, hours_since
from engine.util import UsageStats, get_usage_stats, days_elapsed
from models import Equipment, Rental, Intent, Site, Flag


def get_active_rental(db: Session, equipment_id: str) -> Rental | None:
    return (
        db.query(Rental)
        .filter(Rental.equipment_id == equipment_id, Rental.check_out_at.is_(None))
        .order_by(Rental.id.desc())
        .first()
    )


def get_intent_for_rental(db: Session, rental_id: int | None) -> Intent | None:
    if rental_id is None:
        return None
    return db.query(Intent).filter(Intent.rental_id == rental_id).first()


def has_open_contradiction(db: Session, equipment_id: str) -> bool:
    return (
        db.query(Flag)
        .filter(
            Flag.equipment_id == equipment_id, Flag.status == "OPEN",
            Flag.flag_type.in_(["POSSIBLE_LOSS", "ARRIVED_UNCONFIRMED", "RETURNED_BUT_RUNNING", "TRANSIT_BREACH"]),
        )
        .first()
        is not None
    )


class DetectorPlugin(ABC):
    name: str

    @abstractmethod
    def run(self, db: Session, eq: Equipment, ctx: dict, now: datetime) -> list[dict]:
        """ctx carries whatever the sweep already computed for this asset
        (rental, intent, usage, days, trust) so plugins don't repeat queries."""
        ...


class SignaturePlugin(DetectorPlugin):
    name = "signature_classifier"

    def run(self, db, eq, ctx, now):
        result = signatures.classify(eq, ctx["rental"], ctx["intent"], ctx["usage"], ctx["trust"], ctx["days"], now)
        if result is None:
            return []
        flag = {
            "flag_type": result.flag_type, "severity": result.severity,
            "diagnosis": result.diagnosis, "action": result.action,
            "evidence": {"engine_hrs_day": round(ctx["usage"].avg_engine, 1),
                         "idle_hrs_day": round(ctx["usage"].avg_idle, 1), "days": ctx["days"]},
        }
        if result.flag_type == "GHOST_INVENTORY":
            hrs = hours_since(eq.last_human_confirm_at, now)
            flag["exposure_inr"] = cost.unaccounted_cost_inr(hrs / 24, eq.day_rate_inr)
            flag["audience"] = "DEALER"
        elif result.flag_type == "UNACCOUNTED":
            flag["exposure_inr"] = cost.unaccounted_cost_inr(max(ctx["days"], 1), eq.day_rate_inr)
            flag["audience"] = "DEALER"
        elif result.flag_type == "BREAKDOWN_OR_OVERORDER":
            flag["exposure_inr"] = cost.idle_cost_inr(ctx["usage"].total_idle, eq.day_rate_inr)
            flag["audience"] = "DEALER"
        elif result.flag_type == "UNTRACKED_OPERATOR":
            flag["exposure_inr"] = 0
            flag["audience"] = "SITE_MANAGER"
        elif result.flag_type == "UNDERUTILISED":
            flag["exposure_inr"] = cost.idle_cost_inr(ctx["usage"].total_idle, eq.day_rate_inr)
            flag["audience"] = "DEALER"
        else:
            flag["exposure_inr"] = 0
            flag["audience"] = "DEALER"
        return [flag]


class IntentDeviationPlugin(DetectorPlugin):
    name = "intent_deviation"

    def run(self, db, eq, ctx, now):
        if not ctx["rental"]:
            return []
        result = evaluate_intent_deviation(eq, ctx["rental"], ctx["intent"], ctx["usage"], ctx["days"])
        if result is None:
            return []
        result["audience"] = "DEALER"
        return [result]


class ContradictionPlugin(DetectorPlugin):
    name = "cross_source_contradiction"

    def run(self, db, eq, ctx, now):
        out = []
        site = db.get(Site, eq.current_site_id) if eq.current_site_id else None
        r = ctx["rental"]
        loss = check_possible_loss(eq, r, site)
        if loss:
            out.append(loss)
        arrived = check_arrived_unconfirmed(db, eq, now)
        if arrived:
            out.append(arrived)
        if r:
            returned = check_returned_but_running(eq, r, db)
            if returned:
                out.append(returned)
            breach = check_transit_breach(eq, r, now)
            if breach:
                out.append(breach)
        return out


class OverrunPlugin(DetectorPlugin):
    name = "overrun_prediction"

    def run(self, db, eq, ctx, now):
        if not ctx["rental"]:
            return []
        result = overdue.predicted_overrun(eq, ctx["rental"], ctx["intent"], ctx["usage"])
        return [result] if result else []


class ServicePlugin(DetectorPlugin):
    name = "service_alerts"

    def run(self, db, eq, ctx, now):
        result = service.service_alert(eq)
        return [result] if result else []


REGISTRY: list[DetectorPlugin] = [
    SignaturePlugin(), IntentDeviationPlugin(), ContradictionPlugin(),
    OverrunPlugin(), ServicePlugin(),
]


def _dedupe_and_persist(db: Session, eq: Equipment, flag_dicts: list[dict], now: datetime) -> int:
    raised = 0
    for f in flag_dicts:
        exists = (
            db.query(Flag)
            .filter(Flag.equipment_id == eq.id, Flag.flag_type == f["flag_type"], Flag.status == "OPEN")
            .first()
        )
        if exists:
            continue
        row = Flag(
            equipment_id=eq.id, rental_id=f.get("rental_id"),
            flag_type=f["flag_type"], diagnosis=f["diagnosis"], action=f["action"],
            severity=f["severity"], exposure_inr=int(f.get("exposure_inr", 0)),
            evidence=f.get("evidence", {}), audience=f.get("audience", "DEALER"),
            status="OPEN", created_at=now,
        )
        db.add(row)
        db.flush()
        ev.append(db, "EQUIPMENT", eq.id, ev.FLAG_RAISED,
                  {"flag_id": row.id, "flag_type": row.flag_type, "exposure_inr": row.exposure_inr},
                  "SYSTEM")
        raised += 1
    return raised


def run_all_detectors(db: Session, now: datetime | None = None) -> int:
    """The manual/scheduled sweep. Owner: B. POST /api/detect/run and the
    asyncio detector_loop (Addendum B S2.3) both call this."""
    now = now or ev.now()
    raised = 0
    fleet_rows = []

    for eq in db.query(Equipment).all():
        rental = get_active_rental(db, eq.id)
        intent = get_intent_for_rental(db, rental.id if rental else None)
        usage = get_usage_stats(db, rental.id) if rental else UsageStats(0, 0, 0, 0, 0, 0)
        days = days_elapsed(rental, now) if rental else 0
        contradiction_open = has_open_contradiction(db, eq.id)
        trust_score, _ = compute_trust(eq, rental, intent, contradiction_open, now)

        ctx = {"rental": rental, "intent": intent, "usage": usage, "days": days, "trust": trust_score}

        for plugin in REGISTRY:
            flags = plugin.run(db, eq, ctx, now)
            raised += _dedupe_and_persist(db, eq, flags, now)

        fleet_rows.append({
            "equipment_id": eq.id,
            "engine_hours": usage.avg_engine, "idle_hours": usage.avg_idle,
            "utilisation": usage.avg_engine / max(usage.avg_engine + usage.avg_idle, 1e-9),
            "rental_days": days,
        })

    # Layer 1b -- IsolationForest, fleet-wide (Addendum B S2.5). Suppressed for any
    # asset a rule-based layer already caught, so it adds coverage, not noise.
    if fleet_rows:
        df = pd.DataFrame(fleet_rows).set_index("equipment_id")
        outliers = signatures.detect_statistical_outliers(df)
        for eq_id, is_outlier in outliers.items():
            if not is_outlier:
                continue
            already_open = db.query(Flag).filter(Flag.equipment_id == eq_id, Flag.status == "OPEN").first()
            if already_open:
                continue
            eq = db.get(Equipment, eq_id)
            flag = {
                "flag_type": "STATISTICAL_OUTLIER", "severity": "MEDIUM",
                "diagnosis": "Usage pattern is a statistical outlier versus the rest of the fleet.",
                "action": "Review manually -- flagged by pattern, not by rule",
                "exposure_inr": 0, "audience": "DEALER",
                "evidence": df.loc[eq_id].to_dict(),
            }
            raised += _dedupe_and_persist(db, eq, [flag], now)

    db.commit()
    return raised
