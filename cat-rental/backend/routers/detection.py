# routers/detection.py -- flags, trust, exposure, alerts. Owner: B.

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import events as ev
from db import get_db
from engine.cost import fleet_exposure
from engine.overdue import fleet_alerts
from engine.plugins import get_active_rental, get_intent_for_rental, has_open_contradiction, run_all_detectors
from engine.trust import compute_trust
from models import Equipment, Flag, SystemConfig
from schemas import (
    FlagOut, DismissIn, DismissOut, ExposureOut, AlertOut, TrustOut, DetectRunOut, FlagPrecisionOut,
)
from security import (
    Principal, get_principal, require_dealer, assert_can_view_equipment, flags_audience_for,
)

router = APIRouter(prefix="/api", tags=["detection"])


@router.get("/flags", response_model=list[FlagOut])
def list_flags(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = db.query(Flag).filter(Flag.status == "OPEN", Flag.audience.in_(flags_audience_for(p)))
    if p.role == "SITE_MANAGER":
        site_eq_ids = [e.id for e in db.query(Equipment.id).filter(Equipment.current_site_id.in_(p.site_ids)).all()]
        q = q.filter(Flag.equipment_id.in_(site_eq_ids))
    return q.order_by(Flag.exposure_inr.desc()).all()


@router.post("/flags/{flag_id}/dismiss", response_model=DismissOut)
def dismiss_flag(flag_id: int, body: DismissIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    flag = db.get(Flag, flag_id)
    if not flag:
        raise HTTPException(404, "Not found")
    eq = db.get(Equipment, flag.equipment_id)
    assert_can_view_equipment(eq, p)

    flag.status = "DISMISSED"
    flag.dismissed_reason = body.reason
    
    # Threshold Auto-Tuning
    if body.reason == "EXPECTED":
        if flag.flag_type == "UNDERUTILISED":
            config = db.query(SystemConfig).filter(SystemConfig.key == "IDLE_THRESHOLD").first()
            if config:
                config.value_float += 0.5  # loosen threshold
                config.updated_at = ev.now()
        elif flag.flag_type == "INTENT_DEVIATION":
            config = db.query(SystemConfig).filter(SystemConfig.key == "USAGE_DEV_THRESHOLD").first()
            if config:
                config.value_float += 0.05  # loosen threshold
                config.updated_at = ev.now()

    ev.append(db, "EQUIPMENT", flag.equipment_id, ev.FLAG_DISMISSED,
              {"flag_id": flag.id, "reason": body.reason}, p.role, p.uid)
    db.commit()
    return DismissOut(ok=True)


@router.get("/exposure", response_model=ExposureOut, dependencies=[Depends(require_dealer)])
def exposure(db: Session = Depends(get_db)):
    return fleet_exposure(db)


@router.get("/alerts", response_model=list[AlertOut])
def alerts(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    site_ids = None if p.role == "DEALER" else p.site_ids
    rows = fleet_alerts(db, ev.now(), site_ids=site_ids)
    if p.role == "SITE_MANAGER":
        rows = [r for r in rows if r["audience"] in ("SITE_MANAGER", "BOTH")]
    return rows


@router.get("/trust/{equipment_id}", response_model=TrustOut)
def trust(equipment_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    eq = assert_can_view_equipment(eq, p)
    now = ev.now()
    rental = get_active_rental(db, eq.id)
    intent = get_intent_for_rental(db, rental.id if rental else None)
    contradiction = has_open_contradiction(db, eq.id)
    score, components = compute_trust(eq, rental, intent, contradiction, now)
    return TrustOut(score=score, components=components)


@router.post("/detect/run", response_model=DetectRunOut, dependencies=[Depends(require_dealer)])
def detect_run(db: Session = Depends(get_db)):
    """Manual sweep, demo control -- the asyncio detector_loop calls the same function."""
    raised = run_all_detectors(db)
    return DetectRunOut(flags_raised=raised)


@router.get("/flags/precision", response_model=FlagPrecisionOut, dependencies=[Depends(require_dealer)])
def flag_precision(db: Session = Depends(get_db)):
    """Addendum A Gap 4 -- the metric is the whole point, it's what makes the
    dismissal loop visible. Threshold auto-tuning stays deferred; this ships."""
    acted = db.query(Flag).filter(Flag.status == "RESOLVED").count()
    incorrect = db.query(Flag).filter(Flag.dismissed_reason == "INCORRECT").count()
    total = db.query(Flag).filter(Flag.status.in_(["RESOLVED", "DISMISSED"])).count()
    precision = acted / total if total else 1.0
    return FlagPrecisionOut(precision=round(precision, 2), acted=acted, incorrect=incorrect, total=total)
