# engine/recommend.py -- Recommendation engine, Dealer only. Build Spec S6.9.
# Owner: C. STAGE 1 is a HARD FILTER, built and tested before the scoring -- a
# machine can never be recommended while rented, in transit, due for service, or
# unverified (this closes the ghost-inventory case, master doc S7.3).

from datetime import datetime

import numpy as np
from sklearn.preprocessing import MinMaxScaler

from config import REC_WEIGHTS, TRUST_GHOST_THRESHOLD
from engine.service import is_service_due
from engine.trust import compute_trust
from engine.util import haversine_km, get_usage_stats
from engine.plugins import get_active_rental, get_intent_for_rental, has_open_contradiction
from models import Equipment, Request, Site, UsageLog, Rental


def _historical_util(db, eq_type: str, site_id: str) -> float:
    rows = (
        db.query(UsageLog)
        .join(Rental, UsageLog.rental_id == Rental.id)
        .join(Equipment, UsageLog.equipment_id == Equipment.id)
        .filter(Equipment.type == eq_type, Rental.site_id == site_id)
        .all()
    )
    if not rows:
        return 0.0
    e = sum(r.engine_hours for r in rows)
    i = sum(r.idle_hours for r in rows)
    return e / (e + i) if (e + i) else 0.0


def recommend(db, request: Request, now: datetime | None = None) -> dict:
    from events import now as ev_now
    now = now or ev_now()

    site = db.get(Site, request.site_id)
    same_type_fleet = db.query(Equipment).filter(Equipment.type == request.equipment_type).all()

    candidates_eq = []
    reasons: dict[str, int] = {}
    for eq in same_type_fleet:
        if eq.status != "AVAILABLE":
            reasons["rented_or_unavailable"] = reasons.get("rented_or_unavailable", 0) + 1
            continue
        if is_service_due(eq):
            reasons["due_for_service"] = reasons.get("due_for_service", 0) + 1
            continue
        if eq.spec_tonnes < request.min_spec_tonnes:
            reasons["spec_too_small"] = reasons.get("spec_too_small", 0) + 1
            continue
        rental = get_active_rental(db, eq.id)
        intent = get_intent_for_rental(db, rental.id if rental else None)
        contradiction = has_open_contradiction(db, eq.id)
        trust_score, _ = compute_trust(eq, rental, intent, contradiction, now)
        if trust_score < TRUST_GHOST_THRESHOLD:
            reasons["unverified_at_yard"] = reasons.get("unverified_at_yard", 0) + 1
            continue
        candidates_eq.append((eq, trust_score))

    if not candidates_eq:
        return {"candidates": [], "filtered_out_count": len(same_type_fleet), "filtered_out_reasons": reasons}

    rows = []
    for eq, trust_score in candidates_eq:
        distance_km = (
            haversine_km(eq.lat, eq.lon, site.lat, site.lon)
            if (eq.lat is not None and site is not None) else 0.0
        )
        rows.append({
            "equipment_id": eq.id, "type": eq.type, "spec_tonnes": eq.spec_tonnes,
            "freshness": -eq.total_engine_hours,
            "historical_util": _historical_util(db, eq.type, request.site_id),
            "proximity": -distance_km,
            "trust": trust_score,
            "distance_km": distance_km,
        })

    cols = ["freshness", "historical_util", "proximity", "trust"]
    X = np.array([[r[c] for c in cols] for r in rows], dtype=float)
    X_norm = MinMaxScaler().fit_transform(X) if len(rows) > 1 else np.ones_like(X) * 0.5

    out = []
    for row, norm in zip(rows, X_norm):
        freshness_n, hist_n, prox_n, trust_n = norm
        score = (
            REC_WEIGHTS["freshness"] * freshness_n
            + REC_WEIGHTS["historical_util"] * hist_n
            + REC_WEIGHTS["proximity"] * prox_n
            + REC_WEIGHTS["trust"] * trust_n
        )
        out.append({
            "equipment_id": row["equipment_id"], "type": row["type"], "spec_tonnes": row["spec_tonnes"],
            "score": round(float(score), 3),
            "freshness": round(float(freshness_n), 2), "historical_util": round(float(hist_n), 2),
            "proximity_km": round(row["distance_km"], 1), "trust": round(row["trust"], 2),
        })

    out.sort(key=lambda c: -c["score"])
    return {
        "candidates": out[:3],
        "filtered_out_count": len(same_type_fleet) - len(candidates_eq),
        "filtered_out_reasons": reasons,
    }
