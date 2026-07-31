# engine/recovery.py -- Idle Capital Recovery Engine, the flagship. Build Spec S6.8,
# proximity matching superseded by Addendum B S2.5: BallTree haversine nearest-
# neighbour (idle assets -> open requests) instead of plain numpy, since sklearn is
# already in the stack. Owner: C. Output is not a diagnosis, it is a transaction.

from datetime import datetime

import numpy as np
from sklearn.neighbors import BallTree

from config import INTENT_DEVIATION_FLAG, MIN_DAYS_BEFORE_FLAG, WAIT_COST_PER_DAY_INR
from engine.intent import intent_deviation
from engine.plugins import get_active_rental, get_intent_for_rental
from engine.util import get_usage_stats, days_elapsed
from models import Equipment, Request, Site

EARTH_RADIUS_KM = 6371.0


def recovery_proposals(db, now: datetime | None = None) -> list[dict]:
    from events import now as ev_now
    now = now or ev_now()

    open_reqs = db.query(Request).filter(Request.status == "REQUESTED").all()
    if not open_reqs:
        return []
    req_sites = {r.id: db.get(Site, r.site_id) for r in open_reqs}
    open_reqs = [r for r in open_reqs if req_sites[r.id] is not None]
    if not open_reqs:
        return []

    # One BallTree over every open-request site, queried k-nearest per asset, then
    # filtered by type/spec in distance order -- O(log n) per query at fleet scale.
    coords_rad = np.radians([[req_sites[r.id].lat, req_sites[r.id].lon] for r in open_reqs])
    tree = BallTree(coords_rad, metric="haversine")
    k = min(len(open_reqs), 5)

    out = []
    for eq in db.query(Equipment).filter(Equipment.status == "IN_USE").all():
        rental = get_active_rental(db, eq.id)
        if not rental or eq.lat is None or eq.lon is None:
            continue
        intent = get_intent_for_rental(db, rental.id)
        usage = get_usage_stats(db, rental.id)
        days = days_elapsed(rental, now)
        if days < MIN_DAYS_BEFORE_FLAG:
            continue
        dev = intent_deviation(intent, usage, days)
        if dev is None or dev < INTENT_DEVIATION_FLAG:
            continue

        query_point = np.radians([[eq.lat, eq.lon]])
        dist, idx = tree.query(query_point, k=k)
        dist_km, idx = dist[0] * EARTH_RADIUS_KM, idx[0]

        match = None
        for dist_i, i in zip(dist_km, idx):
            r = open_reqs[int(i)]
            if r.equipment_type == eq.type and r.min_spec_tonnes <= eq.spec_tonnes:
                match = (r, float(dist_i))
                break
        if match is None:
            continue
        r, distance_km = match
        site = req_sites[r.id]

        wait_days = max((now - r.created_at).days, 0)
        idle_cost = int(usage.total_idle * (eq.day_rate_inr / 24))
        recovery_value = idle_cost + wait_days * WAIT_COST_PER_DAY_INR

        out.append({
            "equipment_id": eq.id, "type": eq.type,
            "current_site": eq.current_site_id,
            "utilisation": round(usage.avg_engine / max(usage.avg_engine + usage.avg_idle, 1e-9), 2),
            "intent_deviation": round(dev, 2),
            "idle_cost_accrued_inr": idle_cost,
            "matched_request_id": r.id, "matched_site": site.name,
            "distance_km": round(distance_km, 1),
            "request_age_days": wait_days, "wait_days_saved": wait_days,
            "recovery_value_inr": int(recovery_value),
            "rationale": (
                f"{dev:.0%} below declared need for {days} days. "
                f"{site.name} has an open {eq.type} request raised {wait_days} days ago, "
                f"{distance_km:.0f} km away."
            ),
        })

    return sorted(out, key=lambda p: -p["recovery_value_inr"])
