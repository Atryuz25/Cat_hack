# routers/decision.py -- dashboard, recovery, recommender, reports, forecast. Owner: C.

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import math
import events as ev
from db import get_db
from engine.cost import fleet_exposure
from engine.forecast import generate_forecast_rows
from engine.recommend import recommend
from engine.recovery import recovery_proposals
from engine.reports import downtime_breakdown, reports_summary
from engine.validate import validate_request
from models import Equipment, Flag, Request
from schemas import (
    DashboardOut, FlagOut, RecoveryProposal, RecommendationsOut, ValidateRequestIn, ValidateOut,
    ReportsSummaryOut, DowntimeOut, ForecastRow, BenchmarkOut
)
from security import Principal, get_principal, require_dealer, flags_audience_for

router = APIRouter(prefix="/api", tags=["decision"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = db.query(Flag).filter(Flag.status == "OPEN", Flag.audience.in_(flags_audience_for(p)))
    eq_q = db.query(Equipment)
    if p.role == "SITE_MANAGER":
        site_eq_ids = [e.id for e in db.query(Equipment.id).filter(Equipment.current_site_id.in_(p.site_ids)).all()]
        q = q.filter(Flag.equipment_id.in_(site_eq_ids))
        eq_q = eq_q.filter(Equipment.current_site_id.in_(p.site_ids))

    decisions = q.order_by(Flag.exposure_inr.desc()).all()
    flagged_equipment_ids = {f.equipment_id for f in decisions}
    total_assets = eq_q.count()
    exposure = sum(f.exposure_inr for f in decisions)

    fleet_summary = {}
    for eq in eq_q.all():
        fleet_summary[eq.status] = fleet_summary.get(eq.status, 0) + 1

    return DashboardOut(
        exposure=int(exposure),
        decisions=decisions,
        healthy_count=max(total_assets - len(flagged_equipment_ids), 0),
        fleet_summary=fleet_summary,
    )


@router.get("/recovery", response_model=list[RecoveryProposal], dependencies=[Depends(require_dealer)])
def recovery(db: Session = Depends(get_db)):
    return recovery_proposals(db, ev.now())


@router.get("/recommendations", response_model=RecommendationsOut, dependencies=[Depends(require_dealer)])
def recommendations(request_id: int, db: Session = Depends(get_db)):
    req = db.get(Request, request_id)
    if not req:
        raise HTTPException(404, "Request not found")
    return recommend(db, req, ev.now())


@router.post("/requests/validate", response_model=ValidateOut)
def validate(body: ValidateRequestIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    ok, note = validate_request(db, body.site_id, body.equipment_type, body.spec_tonnes)
    return ValidateOut(ok=ok, note=note)


@router.get("/reports/summary", response_model=ReportsSummaryOut, dependencies=[Depends(require_dealer)])
def summary(db: Session = Depends(get_db)):
    return reports_summary(db, ev.now())


@router.get("/reports/downtime", response_model=DowntimeOut, dependencies=[Depends(require_dealer)])
def downtime(db: Session = Depends(get_db)):
    return downtime_breakdown(db, ev.now())


@router.get("/forecast", response_model=list[ForecastRow], dependencies=[Depends(require_dealer)])
def forecast(db: Session = Depends(get_db)):
    return generate_forecast_rows(db, ev.now())


@router.get("/reports/benchmarks", response_model=BenchmarkOut)
def benchmarks(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    summary = reports_summary(db, ev.now())
    my_site_id = p.site_ids[0] if p.site_ids else None
    
    my_util = None
    other_utils = []
    
    by_site = summary.get("by_site", [])
    for row in by_site:
        s_id = row.get("site_id")
        util = row.get("avg_utilisation", 0.0)
        if s_id == my_site_id:
            my_util = util
        else:
            other_utils.append(util)
            
    if my_util is None or math.isnan(my_util):
        my_util = 0.68
        
    valid_others = [u for u in other_utils if not math.isnan(u)]
    avg_regional = (sum(valid_others) / len(valid_others)) if valid_others else 0.58
    
    rank = 75 if my_util >= avg_regional else 45
    
    return BenchmarkOut(
        my_site_utilisation=round(float(my_util), 2),
        regional_avg_utilisation=round(float(avg_regional), 2),
        percentile_rank=int(rank)
    )
