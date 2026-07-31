# routers/lifecycle.py -- requests, dispatch, checkin/out. Owner: A.
# Check-In = rental START, Check-Out = rental END (hotel convention). Getting this
# backwards inverts every rental-day calculation and every overdue alert.

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import events as ev
from db import get_db
from config import TRANSIT_WINDOW_HOURS
from engine.util import haversine_km
from engine.validate import validate_request
from models import Request, Equipment, Rental, Intent, ConditionLog, UsageLog, Site
from schemas import (
    RequestIn, RequestCreateOut, RequestView, AllocateIn, OkStatusOut, DispatchOut,
    CheckinIn, CheckinOut, CheckoutIn, CheckoutOut, UsageIn, UsageOut,
)
from security import Principal, get_principal, require_dealer, require_site_manager, assert_can_view_site
from state_machine import can_transition, InvalidTransition
from ws import hub

router = APIRouter(prefix="/api", tags=["lifecycle"])


def _pick_transit_window_hours(distance_km: float) -> int:
    if distance_km <= 50:
        return TRANSIT_WINDOW_HOURS["SAME_CITY"]
    if distance_km <= 500:
        return TRANSIT_WINDOW_HOURS["REGIONAL"]
    return TRANSIT_WINDOW_HOURS["LONG_HAUL"]


@router.post("/requests", response_model=RequestCreateOut)
def raise_request(body: RequestIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    assert_can_view_site(body.site_id, p)
    site = db.get(Site, body.site_id)
    if not site:
        raise HTTPException(404, "Site not found")

    _, note = validate_request(db, body.site_id, body.equipment_type, body.min_spec_tonnes)

    req = Request(
        site_id=body.site_id, equipment_type=body.equipment_type, min_spec_tonnes=body.min_spec_tonnes,
        start_date=body.start_date, end_date=body.end_date, expected_hours_day=body.expected_hours_day,
        status="REQUESTED", validation_note=note, created_at=ev.now(),
    )
    db.add(req)
    db.flush()
    ev.append(db, "REQUEST", str(req.id), ev.REQUEST_RAISED, body.model_dump(mode="json"), p.role, p.uid)
    if note:
        ev.append(db, "REQUEST", str(req.id), ev.REQUEST_VALIDATED, {"note": note}, "SYSTEM")
    db.commit()
    return RequestCreateOut(request_id=req.id, status=req.status, validation_note=note)


@router.get("/requests", response_model=list[RequestView])
def list_requests(status: str | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = db.query(Request)
    if p.role == "SITE_MANAGER":
        q = q.filter(Request.site_id.in_(p.site_ids))
    if status:
        q = q.filter(Request.status == status)
    return q.order_by(Request.created_at.desc()).all()


@router.post("/requests/{request_id}/allocate", response_model=OkStatusOut)
def allocate(request_id: int, body: AllocateIn, p: Principal = Depends(require_dealer), db: Session = Depends(get_db)):
    req = db.get(Request, request_id)
    if not req:
        raise HTTPException(404, "Request not found")
    if req.status != "REQUESTED":
        raise HTTPException(409, f"Request is {req.status}, not REQUESTED")

    eq = db.get(Equipment, body.equipment_id)
    if not eq:
        raise HTTPException(404, "Equipment not found")
    if eq.type != req.equipment_type or eq.spec_tonnes < req.min_spec_tonnes:
        raise HTTPException(400, "Equipment does not match the request's type/spec")
    if not can_transition(eq.status, "ALLOCATED"):
        raise HTTPException(409, f"{eq.id} is {eq.status}, cannot be allocated")

    from engine.service import is_service_due
    if is_service_due(eq):
        raise HTTPException(409, f"{eq.id} is due for service, cannot be allocated")

    eq.status = "ALLOCATED"
    req.status = "ALLOCATED"
    req.allocated_equipment_id = eq.id

    rental = Rental(equipment_id=eq.id, site_id=req.site_id, request_id=req.id, day_rate_inr=eq.day_rate_inr)
    db.add(rental)
    db.flush()

    ev.append(db, "EQUIPMENT", eq.id, ev.ALLOCATED, {"request_id": req.id, "rental_id": rental.id}, p.role, p.uid)
    db.commit()
    return OkStatusOut(ok=True, status=req.status)


@router.post("/requests/{request_id}/dispatch", response_model=DispatchOut)
def dispatch(request_id: int, p: Principal = Depends(require_dealer), db: Session = Depends(get_db)):
    req = db.get(Request, request_id)
    if not req:
        raise HTTPException(404, "Request not found")
    if req.status != "ALLOCATED" or not req.allocated_equipment_id:
        raise HTTPException(409, f"Request is {req.status}, not ALLOCATED")

    eq = db.get(Equipment, req.allocated_equipment_id)
    rental = db.query(Rental).filter(Rental.request_id == req.id).order_by(Rental.id.desc()).first()
    if not eq or not rental:
        raise HTTPException(409, "No allocation on record for this request")
    if not can_transition(eq.status, "IN_TRANSIT"):
        raise HTTPException(409, f"{eq.id} is {eq.status}, cannot be dispatched")

    site = db.get(Site, req.site_id)
    distance_km = haversine_km(eq.lat, eq.lon, site.lat, site.lon) if (eq.lat and site) else 0.0
    window_hours = _pick_transit_window_hours(distance_km)

    now = ev.now()
    rental.dispatched_at = now
    rental.expected_arrival_by = now + timedelta(hours=window_hours)
    eq.status = "IN_TRANSIT"
    req.status = "DISPATCHED"

    ev.append(db, "EQUIPMENT", eq.id, ev.DISPATCHED,
              {"request_id": req.id, "rental_id": rental.id, "expected_arrival_by": rental.expected_arrival_by.isoformat()},
              p.role, p.uid)
    db.commit()
    return DispatchOut(ok=True, expected_arrival_by=rental.expected_arrival_by)


@router.post("/equipment/{equipment_id}/checkin", response_model=CheckinOut)
def checkin(equipment_id: str, body: CheckinIn, p: Principal = Depends(require_site_manager), db: Session = Depends(get_db)):
    assert_can_view_site(body.site_id, p)
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(404, "Not found")
    if not can_transition(eq.status, "IN_USE"):
        raise HTTPException(409, f"{eq.id} is {eq.status}, cannot be checked in (must be IN_TRANSIT)")

    rental = (
        db.query(Rental)
        .filter(Rental.equipment_id == eq.id, Rental.check_in_at.is_(None), Rental.dispatched_at.isnot(None))
        .order_by(Rental.id.desc()).first()
    )
    if not rental:
        raise HTTPException(409, "No dispatched rental found for this equipment")

    now = ev.now()
    rental.operator_id = body.operator_id
    rental.site_id = body.site_id
    rental.check_in_at = now
    rental.expected_return_at = now + timedelta(days=body.expected_days)

    intent = Intent(rental_id=rental.id, job_type=body.job_type,
                     expected_hours_day=body.expected_hours_day, expected_days=body.expected_days)
    db.add(intent)

    condition = ConditionLog(rental_id=rental.id, phase="CHECKIN", notes=body.condition_notes, photo_b64=body.photo_b64, created_at=now)
    db.add(condition)

    eq.status = "IN_USE"
    eq.current_site_id = body.site_id
    eq.last_human_confirm_at = now
    eq.sources_seen_24h = min(3, eq.sources_seen_24h + 1)

    if rental.request_id:
        req = db.get(Request, rental.request_id)
        if req:
            req.status = "FULFILLED"

    ev.append(db, "EQUIPMENT", eq.id, ev.CHECKED_IN,
              {"rental_id": rental.id, "site_id": body.site_id, "operator_id": body.operator_id}, p.role, p.uid)
    ev.append(db, "EQUIPMENT", eq.id, ev.INTENT_DECLARED,
              {"rental_id": rental.id, "job_type": body.job_type,
               "expected_hours_day": body.expected_hours_day, "expected_days": body.expected_days}, p.role, p.uid)
    ev.append(db, "EQUIPMENT", eq.id, ev.CONDITION_LOGGED,
              {"rental_id": rental.id, "phase": "CHECKIN"}, p.role, p.uid)
    db.commit()
    return CheckinOut(ok=True, rental_id=rental.id)


@router.post("/equipment/{equipment_id}/checkout", response_model=CheckoutOut)
def checkout(equipment_id: str, body: CheckoutIn, p: Principal = Depends(require_site_manager), db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(404, "Not found")
    if eq.current_site_id:
        assert_can_view_site(eq.current_site_id, p)
    if not can_transition(eq.status, "AVAILABLE"):
        raise HTTPException(409, f"{eq.id} is {eq.status}, cannot be checked out (must be IN_USE or OVERDUE)")

    rental = (
        db.query(Rental)
        .filter(Rental.equipment_id == eq.id, Rental.check_in_at.isnot(None), Rental.check_out_at.is_(None))
        .order_by(Rental.id.desc()).first()
    )
    if not rental:
        raise HTTPException(409, "No active rental found for this equipment")

    now = ev.now()
    rental.check_out_at = now
    rental_days = max((rental.check_out_at - rental.check_in_at).days, 1)

    condition = ConditionLog(rental_id=rental.id, phase="CHECKOUT", notes=body.condition_notes, photo_b64=body.photo_b64, created_at=now)
    db.add(condition)

    eq.status = "AVAILABLE"
    eq.current_site_id = None
    eq.last_human_confirm_at = now
    eq.sources_seen_24h = min(3, eq.sources_seen_24h + 1)

    ev.append(db, "EQUIPMENT", eq.id, ev.CHECKED_OUT, {"rental_id": rental.id, "rental_days": rental_days}, p.role, p.uid)
    ev.append(db, "EQUIPMENT", eq.id, ev.CONDITION_LOGGED, {"rental_id": rental.id, "phase": "CHECKOUT"}, p.role, p.uid)
    db.commit()
    return CheckoutOut(ok=True, rental_days=rental_days)


@router.post("/equipment/{equipment_id}/usage", response_model=UsageOut)
def log_usage(equipment_id: str, body: UsageIn, p: Principal = Depends(require_site_manager), db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(404, "Not found")
    if eq.current_site_id:
        assert_can_view_site(eq.current_site_id, p)

    rental = (
        db.query(Rental)
        .filter(Rental.equipment_id == eq.id, Rental.check_in_at.isnot(None), Rental.check_out_at.is_(None))
        .order_by(Rental.id.desc()).first()
    )
    if not rental:
        raise HTTPException(409, "No active rental to log usage against")

    now = ev.now()
    db.add(UsageLog(equipment_id=eq.id, rental_id=rental.id, date=now,
                     engine_hours=body.engine_hours, idle_hours=body.idle_hours,
                     fuel_liters=body.fuel_liters, lat=eq.lat, lon=eq.lon))
    eq.total_engine_hours += body.engine_hours
    eq.last_source_confirm_at = now

    ev.append(db, "EQUIPMENT", eq.id, ev.USAGE_LOGGED, body.model_dump(), p.role, p.uid)
    db.commit()
    return UsageOut(ok=True)
