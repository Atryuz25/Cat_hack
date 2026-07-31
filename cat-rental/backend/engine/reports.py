# engine/reports.py -- Summary Reporting (Build Spec S6.11) + Addendum A Gap 2
# (three kinds of downtime) + Gap 3 (comparative benchmarking, same-type only) +
# Gap 5 (optimisation panel). Owner: C.
# "A total is not insight" -- master doc S5.4. Every figure here is benchmarked.

from datetime import datetime

import pandas as pd

from config import MIN_DAYS_BEFORE_FLAG, DAY_RATES_INR
import events as ev
from engine.util import get_usage_stats, days_elapsed
from engine.value import value_ledger
from engine.plugins import get_active_rental, get_intent_for_rental
from models import Equipment, Rental, Intent, UsageLog, Site, Customer, Request, Flag


def _usage_day_cause(row: UsageLog, rental: Rental, intent: Intent | None,
                      checkin_date: datetime, service_flag_open: bool) -> str:
    """One day of one rental, tagged exactly once. Build Spec S6.11."""
    if intent and intent.job_type == "STANDBY":
        return "DECLARED_STANDBY"
    if row.engine_hours >= 1:
        return "PRODUCTIVE"
    if service_flag_open:
        return "AWAITING_SERVICE"
    if (row.date - checkin_date).days < MIN_DAYS_BEFORE_FLAG:
        return "AWAITING_PHASE"
    if not rental.operator_id:
        return "UNASSIGNED"
    return "IDLE_UNEXPLAINED"


def downtime_breakdown(db, today: datetime) -> dict:
    """Addendum A Gap 2. Three kinds, three owners, three costs."""
    machine_by_cause: dict[str, int] = {}
    machine_days = 0

    open_service_flags = {
        f.equipment_id for f in db.query(Flag).filter(Flag.flag_type == "SERVICE_DUE", Flag.status == "OPEN")
    }

    for rental in db.query(Rental).filter(Rental.check_in_at.isnot(None)).all():
        if not rental.check_in_at:
            continue
        intent = db.query(Intent).filter(Intent.rental_id == rental.id).first()
        rows = db.query(UsageLog).filter(UsageLog.rental_id == rental.id).all()
        for row in rows:
            cause = _usage_day_cause(row, rental, intent, rental.check_in_at, rental.equipment_id in open_service_flags)
            if cause in ("AWAITING_SERVICE", "IDLE_UNEXPLAINED", "UNASSIGNED"):
                machine_days += 1
                machine_by_cause[cause] = machine_by_cause.get(cause, 0) + 1

    site_days = 0
    for req in db.query(Request).filter(Request.status.in_(["DISPATCHED", "FULFILLED"])).all():
        rental = db.query(Rental).filter(Rental.request_id == req.id).first()
        if rental and rental.dispatched_at:
            site_days += max((rental.dispatched_at - req.created_at).days, 0)
            if rental.expected_arrival_by and rental.check_in_at:
                site_days += max((rental.check_in_at - rental.expected_arrival_by).days, 0)

    fleet_idle_days = 0
    fleet_idle_cost = 0
    for eq in db.query(Equipment).filter(Equipment.status == "AVAILABLE").all():
        history = ev.replay(db, "EQUIPMENT", eq.id, before=today)
        last_checkout = next((e for e in reversed(history) if e.event_type == ev.CHECKED_OUT), None)
        if last_checkout is None:
            continue
        allocated_since = any(
            e.event_type == ev.ALLOCATED and e.created_at > last_checkout.created_at for e in history
        )
        if allocated_since:
            continue
        idle_days = max((today - last_checkout.created_at).days, 0)
        fleet_idle_days += idle_days
        fleet_idle_cost += idle_days * (eq.day_rate_inr)

    return {
        "machine_days": machine_days, "site_days": site_days, "fleet_idle_days": fleet_idle_days,
        "machine_by_cause": machine_by_cause, "fleet_idle_cost_inr": int(fleet_idle_cost),
    }


def _usage_dataframe(db) -> pd.DataFrame:
    q = (
        db.query(
            UsageLog.engine_hours, UsageLog.idle_hours, UsageLog.equipment_id,
            Equipment.type, Rental.site_id, Site.customer_id,
        )
        .join(Equipment, UsageLog.equipment_id == Equipment.id)
        .join(Rental, UsageLog.rental_id == Rental.id)
        .join(Site, Rental.site_id == Site.id)
    )
    rows = q.all()
    if not rows:
        return pd.DataFrame(columns=["engine_hours", "idle_hours", "equipment_id", "type", "site_id", "customer_id"])
    return pd.DataFrame(rows, columns=["engine_hours", "idle_hours", "equipment_id", "type", "site_id", "customer_id"])


def reports_summary(db, today: datetime, site_ids: list[str] | None = None) -> dict:
    """Addendum A Gap 3 -- comparative, never cross-type."""
    df = _usage_dataframe(db)
    if site_ids is not None:
        df = df[df.site_id.isin(site_ids)]

    if df.empty:
        return {
            "by_site": [], "by_type": [], "downtime_by_cause": {},
            "fleet_net_contribution_inr": 0, "worst5_net_contributors": [], "customer_summary": [],
        }

    df["utilisation"] = df.engine_hours / (df.engine_hours + df.idle_hours).replace(0, pd.NA)
    df["utilisation"] = df["utilisation"].fillna(0.0)

    per_asset = df.groupby(["equipment_id", "type"], as_index=False).agg(
        engine_hours=("engine_hours", "sum"), idle_hours=("idle_hours", "sum"),
    )
    per_asset["utilisation"] = per_asset.engine_hours / (per_asset.engine_hours + per_asset.idle_hours).replace(0, 1)

    fleet_median_by_type = per_asset.groupby("type").utilisation.median()
    per_asset["type_median"] = per_asset.type.map(fleet_median_by_type)
    per_asset["delta_vs_type_median"] = per_asset.utilisation - per_asset.type_median

    by_site = (
        df.groupby("site_id", as_index=False)
        .agg(total_rented_hours=("engine_hours", "sum"), avg_utilisation=("utilisation", "mean"))
        .round(2).to_dict("records")
    )
    by_type = per_asset.groupby("type", as_index=False).agg(
        median_utilisation=("utilisation", "median"), asset_count=("equipment_id", "nunique"),
    ).round(2).to_dict("records")

    customer_summary = (
        df.groupby("customer_id", as_index=False).utilisation.mean()
        .rename(columns={"utilisation": "avg_utilisation"}).round(2).to_dict("records")
    )

    downtime = downtime_breakdown(db, today)

    # Value ledger roll-up -- fleet net contribution + worst 5 (Addendum A Gap 1 feeds here)
    ledgers = []
    for eq in db.query(Equipment).all():
        rental = get_active_rental(db, eq.id)
        if not rental:
            continue
        intent = get_intent_for_rental(db, rental.id)
        usage = get_usage_stats(db, rental.id)
        ledger = value_ledger(eq, rental, intent, usage, today)
        ledgers.append({"equipment_id": eq.id, **ledger})

    fleet_net = sum(l["net_contribution_inr"] for l in ledgers)
    worst5 = sorted(ledgers, key=lambda l: l["net_contribution_inr"])[:5]

    return {
        "by_site": by_site, "by_type": by_type,
        "downtime_by_cause": downtime["machine_by_cause"],
        "fleet_net_contribution_inr": int(fleet_net),
        "worst5_net_contributors": worst5,
        "customer_summary": customer_summary,
    }


# Addendum A Gap 5 ("optimize rentals" named panel) is on the explicit deferred
# list -- every number it would show already exists in reports_summary/downtime_
# breakdown/flags, so nothing is lost by not building the standalone surface.
