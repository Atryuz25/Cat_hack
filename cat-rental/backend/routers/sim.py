# routers/sim.py -- demo control surface for simulator.py. Owner: A.
# Build Spec S6.13: /api/sim/advance is not a gimmick -- it's how you demo a T-2
# alert without waiting two days. Dealer only: this is a demo/ops control, not a
# customer-facing feature.

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from db import get_db
import simulator as sim
from schemas import AdvanceOut
from security import require_dealer

router = APIRouter(prefix="/api/sim", tags=["simulator"])


@router.post("/inject/loss/{equipment_id}")
def inject_loss(equipment_id: str, p=Depends(require_dealer), db: Session = Depends(get_db)):
    if not sim.inject_loss(db, equipment_id):
        raise HTTPException(404, "Not found")
    return {"ok": True}


@router.post("/inject/arrival/{equipment_id}")
def inject_arrival(equipment_id: str, p=Depends(require_dealer), db: Session = Depends(get_db)):
    if not sim.inject_arrival(db, equipment_id):
        raise HTTPException(404, "Not found")
    return {"ok": True}


@router.post("/advance", response_model=AdvanceOut)
def advance(days: int = 1, p=Depends(require_dealer), db: Session = Depends(get_db)):
    if days < 1:
        raise HTTPException(400, "days must be >= 1")
    new_now = sim.advance(db, days)
    return AdvanceOut(ok=True, days_advanced=days, simulated_now=new_now)
