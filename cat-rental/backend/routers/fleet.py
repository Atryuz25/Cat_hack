# routers/fleet.py -- equipment, fleet state, time-travel. Owner: A.
# GET /api/fleet/state?at= is Build Spec S6.13's stated demo moment: "show me the
# fleet as it looked last Tuesday" -- what the dealer knew when they allocated.

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

import events as ev
from db import get_db
from engine.cost import idle_cost_inr
from engine.intent import intent_deviation
from engine.plugins import get_active_rental, get_intent_for_rental, has_open_contradiction
from engine.service import service_hours_since
from engine.trust import compute_trust
from engine.util import get_usage_stats, days_elapsed, UsageStats, utilisation
from engine.value import value_ledger
from models import Equipment, Site, Flag, Rental
from schemas import EquipmentView, EquipmentDetail
from security import Principal, get_principal, scope_equipment, assert_can_view_equipment
from state_machine import can_transition

router = APIRouter(prefix="/api", tags=["fleet"])


def _reconstruct_state_at(db: Session, eq: Equipment, at: datetime) -> tuple[str, str | None, int | None]:
    history = ev.replay(db, "EQUIPMENT", eq.id, before=at)
    status, site_id, rental_id = "AVAILABLE", None, None
    for e in history:
        if e.event_type == ev.ALLOCATED:
            status = "ALLOCATED"
            rental_id = (e.payload or {}).get("rental_id", rental_id)
        elif e.event_type == ev.DISPATCHED:
            status = "IN_TRANSIT"
            rental_id = (e.payload or {}).get("rental_id", rental_id)
        elif e.event_type == ev.CHECKED_IN:
            status = "IN_USE"
            site_id = (e.payload or {}).get("site_id", site_id)
            rental_id = (e.payload or {}).get("rental_id", rental_id)
        elif e.event_type == ev.CHECKED_OUT:
            status = "AVAILABLE"
            site_id = None
    if status == "IN_USE" and rental_id:
        rental = db.get(Rental, rental_id)
        if rental and rental.expected_return_at and at > rental.expected_return_at:
            status = "OVERDUE"
    return status, site_id, rental_id


def equipment_view(db: Session, eq: Equipment, now: datetime, at: datetime | None = None) -> dict:
    effective_now = at or now

    if at is None:
        status, site_id = eq.status, eq.current_site_id
        rental = get_active_rental(db, eq.id)
    else:
        status, site_id, rental_id = _reconstruct_state_at(db, eq, at)
        rental = db.get(Rental, rental_id) if rental_id else None

    intent = get_intent_for_rental(db, rental.id if rental else None)
    usage = get_usage_stats(db, rental.id, before=at) if rental else UsageStats(0, 0, 0, 0, 0, 0)
    days = days_elapsed(rental, effective_now) if rental else 0
    contradiction_open = has_open_contradiction(db, eq.id) if at is None else False
    trust_score, _ = compute_trust(eq, rental, intent, contradiction_open, effective_now)
    dev = intent_deviation(intent, usage, days)

    if at is None:
        flags = db.query(Flag).filter(Flag.equipment_id == eq.id, Flag.status == "OPEN").all()
    else:
        # "Open as of `at`": created before `at`, and not yet dismissed at that point
        # (dismissal time comes from the event log, since Flag itself has no timestamp for it).
        candidates = db.query(Flag).filter(Flag.equipment_id == eq.id, Flag.created_at <= at).all()
        dismiss_events = ev.replay(db, "EQUIPMENT", eq.id, before=at)
        dismissed_ids = {
            (e.payload or {}).get("flag_id") for e in dismiss_events if e.event_type == ev.FLAG_DISMISSED
        }
        flags = [f for f in candidates if f.id not in dismissed_ids]
    exposure = sum(f.exposure_inr for f in flags)

    site = db.get(Site, site_id) if site_id else None
    value = value_ledger(eq, rental, intent, usage, effective_now) if rental else None

    return {
        "id": eq.id, "type": eq.type, "spec_tonnes": eq.spec_tonnes, "status": status,
        "site_id": site_id, "site_name": site.name if site else None,
        "operator_id": rental.operator_id if rental else None,
        "customer_id": site.customer_id if site else None,
        "lat": eq.lat, "lon": eq.lon, "day_rate_inr": eq.day_rate_inr,
        "engine_hours_day": round(usage.avg_engine, 1), "idle_hours_day": round(usage.avg_idle, 1),
        "utilisation": round(utilisation(usage.avg_engine, usage.avg_idle), 2),
        "intent": {"job_type": intent.job_type, "expected_hours_day": intent.expected_hours_day,
                   "expected_days": intent.expected_days} if intent else None,
        "intent_deviation": round(dev, 2) if dev is not None else None,
        "rental_days_elapsed": days if rental else None,
        "expected_return_at": rental.expected_return_at if rental else None,
        "check_in_at": rental.check_in_at if rental else None,
        "dispatched_at": rental.dispatched_at if rental else None,
        "trust_score": trust_score, "open_flags": len(flags), "exposure_inr": int(exposure),
        "value": value,
    }


@router.get("/equipment", response_model=list[EquipmentView])
def list_equipment(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    now = ev.now()
    q = scope_equipment(db.query(Equipment), p)
    return [equipment_view(db, eq, now) for eq in q.all()]


@router.get("/equipment/{equipment_id}", response_model=EquipmentDetail)
def get_equipment(equipment_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    eq = assert_can_view_equipment(eq, p)
    now = ev.now()
    view = equipment_view(db, eq, now)

    rental = get_active_rental(db, eq.id)
    condition_logs, usage_history = [], []
    if rental:
        from models import ConditionLog, UsageLog
        condition_logs = [
            {"phase": c.phase, "notes": c.notes, "created_at": c.created_at.isoformat()}
            for c in db.query(ConditionLog).filter(ConditionLog.rental_id == rental.id).all()
        ]
        usage_history = [
            {"date": u.date.isoformat(), "engine_hours": u.engine_hours, "idle_hours": u.idle_hours,
             "fuel_liters": u.fuel_liters}
            for u in db.query(UsageLog).filter(UsageLog.rental_id == rental.id).order_by(UsageLog.date).all()
        ]
    open_flag_list = [
        {"id": f.id, "flag_type": f.flag_type, "severity": f.severity, "exposure_inr": f.exposure_inr}
        for f in db.query(Flag).filter(Flag.equipment_id == eq.id, Flag.status == "OPEN").all()
    ]
    from config import SERVICE_INTERVAL_HOURS
    return {**view, "condition_logs": condition_logs, "usage_history": usage_history,
            "open_flag_list": open_flag_list,
            "service_due_in_hours": max(0.0, SERVICE_INTERVAL_HOURS - service_hours_since(eq))}


@router.get("/fleet/state", response_model=list[EquipmentView])
def fleet_state(at: datetime = Query(...), p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if at.tzinfo is not None:
        at = at.replace(tzinfo=None)
    now = ev.now()
    q = scope_equipment(db.query(Equipment), p)
    return [equipment_view(db, eq, now, at=at) for eq in q.all()]


@router.post("/equipment/{equipment_id}/service")
def send_to_service(equipment_id: str, action: str = Query(..., pattern="^(start|complete)$"),
                     p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Not in the frozen S5 contract but required for IN_SERVICE to ever be reached --
    the model has the state, something has to drive the transition. Dealer only."""
    from fastapi import HTTPException
    if p.role != "DEALER":
        raise HTTPException(403, "Dealer access required")
    eq = db.get(Equipment, equipment_id)
    if eq is None:
        raise HTTPException(404, "Not found")
    target = "IN_SERVICE" if action == "start" else "AVAILABLE"
    if not can_transition(eq.status, target):
        raise HTTPException(409, f"{eq.status} -> {target} is not a legal transition")
    eq.status = target
    if action == "complete":
        eq.last_service_hours = eq.total_engine_hours
    db.commit()
    ev.append(db, "EQUIPMENT", eq.id, "SERVICE_" + action.upper(), {}, p.role, p.uid)
    db.commit()
    return {"ok": True, "status": eq.status}
