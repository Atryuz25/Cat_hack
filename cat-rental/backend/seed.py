# seed.py -- 60 assets, 6 sites, 18 months of request history, the 7 real rows
# preserved verbatim. Owner: A. Run from the backend/ directory:
#   python seed.py --reset

import argparse
from pathlib import Path

from dotenv import load_dotenv

# Load .env before any db imports so DATABASE_URL is available.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
import random
from datetime import datetime, timedelta

import numpy as np
from faker import Faker

from config import DAY_RATES_INR
import events as ev
from db import Base, SessionLocal, engine, enforce_append_only
from models import (
    Customer, Site, Operator, Equipment, Request, Rental, Intent, UsageLog,
    ConditionLog, User,
)
from security import pwd_context

fake = Faker()
random.seed(42)
np.random.seed(42)
Faker.seed(42)

TYPES = ["Excavator", "Bulldozer", "Crane", "Grader"]
SPEC_RANGE = {"Excavator": (14, 25), "Bulldozer": (18, 28), "Crane": (25, 45), "Grader": (10, 18)}
JOB_TYPES = ["EXCAVATION", "LOADING", "GRADING", "HAULING", "STANDBY"]

# Maharashtra-ish coordinates so distances/haversine read as plausible on stage.
SITE_COORDS = {
    "S001": (19.9975, 73.7898, "Nashik Yard"),
    "S002": (18.5204, 73.8567, "Pune Site 2"),
    "S003": (19.2813, 73.0483, "Bhiwandi Yard"),
    "S004": (19.0330, 73.0297, "Panvel Site 4"),
    "S005": (18.6298, 73.7997, "Hinjewadi Site 5"),
    "S006": (20.0059, 73.7910, "Nashik Site 6"),
}
CUSTOMERS = [
    ("C001", "Shree Constructions", ["S001", "S002"]),
    ("C002", "Konkan Infra", ["S003", "S004"]),
    ("C003", "Deccan Builders", ["S005", "S006"]),
]

# Build Spec S2.1 -- verbatim, this is the answer key the rules were derived from.
REAL_ROWS = [
    dict(id="EQX1001", type="Excavator", site_id="S003", check_in="2025-04-01", check_out="2025-04-16",
         engine=1.5, idle=10, days=15, operator="OP101"),
    dict(id="EQX1002", type="Crane", site_id=None, check_in="2025-03-10", check_out="2025-03-30",
         engine=0, idle=11, days=20, operator=None),
    dict(id="EQX1003", type="Bulldozer", site_id="S002", check_in="2025-02-15", check_out="2025-03-11",
         engine=7.5, idle=0.5, days=25, operator="OP203"),
    dict(id="EQX1004", type="Excavator", site_id="S004", check_in="2025-05-05", check_out="2025-05-15",
         engine=2, idle=9, days=10, operator="OP106"),
    dict(id="EQX1005", type="Bulldozer", site_id="S006", check_in="2025-01-01", check_out="2025-01-31",
         engine=8, idle=0, days=30, operator="OP301"),
    dict(id="EQX1006", type="Grader", site_id="S001", check_in="2025-04-05", check_out="2025-04-23",
         engine=3, idle=6, days=18, operator="OP114"),
    dict(id="EQX1007", type="Excavator", site_id=None, check_in="2025-03-20", check_out="2025-04-01",
         engine=0, idle=12, days=12, operator=None),
]
REAL_OPERATOR_CUSTOMER = {  # which customer each real operator belongs to (via their row's site)
    "OP101": "C002", "OP203": "C001", "OP106": "C002", "OP301": "C003", "OP114": "C001",
}


def _site_customer(site_id: str) -> str:
    for cid, _, sites in CUSTOMERS:
        if site_id in sites:
            return cid
    raise KeyError(site_id)


def seed(db):
    now = ev.now()

    # -- Customers, Sites, Operators --------------------------------------------------
    for cid, name, _ in CUSTOMERS:
        db.add(Customer(id=cid, name=name))
    for sid, (lat, lon, name) in SITE_COORDS.items():
        db.add(Site(id=sid, customer_id=_site_customer(sid), name=name, lat=lat, lon=lon, radius_km=2.0))

    for op_id, cid in REAL_OPERATOR_CUSTOMER.items():
        db.add(Operator(id=op_id, name=fake.name(), customer_id=cid))
    synthetic_operators = []
    for cid, _, _ in CUSTOMERS:
        for i in range(6):
            op_id = f"OP{cid[-3:]}{i:02d}"
            db.add(Operator(id=op_id, name=fake.name(), customer_id=cid))
            synthetic_operators.append((op_id, cid))
    db.flush()

    ops_by_customer: dict[str, list[str]] = {}
    for op_id, cid in list(REAL_OPERATOR_CUSTOMER.items()) + synthetic_operators:
        ops_by_customer.setdefault(cid, []).append(op_id)

    # -- Users (Addendum B) -------------------------------------------------------------
    db.add(User(username="dealer", password_hash=pwd_context.hash("dealer123"),
                role="DEALER", customer_id=None, dealer_id="D001", site_ids=[]))
    sm_usernames = {"C001": "sm_shree", "C002": "sm_konkan", "C003": "sm_deccan"}
    for cid, _, sites in CUSTOMERS:
        db.add(User(username=sm_usernames[cid], password_hash=pwd_context.hash("site123"),
                    role="SITE_MANAGER", customer_id=cid, dealer_id=None, site_ids=sites))
    db.flush()

    # -- Equipment: 7 real rows + 53 synthetic = 60 -------------------------------------
    for row in REAL_ROWS:
        db.add(Equipment(
            id=row["id"], type=row["type"], spec_tonnes=random.uniform(*SPEC_RANGE[row["type"]]),
            status="AVAILABLE", current_site_id=None, day_rate_inr=DAY_RATES_INR[row["type"]],
            total_engine_hours=row["engine"] * row["days"], last_service_hours=0.0,
            lat=SITE_COORDS[row["site_id"]][0] if row["site_id"] else None,
            lon=SITE_COORDS[row["site_id"]][1] if row["site_id"] else None,
            last_source_confirm_at=datetime.fromisoformat(row["check_out"]),
            last_human_confirm_at=datetime.fromisoformat(row["check_out"]),
            sources_seen_24h=0, created_at=datetime.fromisoformat(row["check_in"]) - timedelta(days=30),
        ))
    db.flush()

    for row in REAL_ROWS:
        check_in = datetime.fromisoformat(row["check_in"])
        check_out = datetime.fromisoformat(row["check_out"])
        rental = Rental(
            equipment_id=row["id"], site_id=row["site_id"], operator_id=row["operator"], request_id=None,
            check_in_at=check_in, expected_return_at=check_out, check_out_at=check_out,
            day_rate_inr=DAY_RATES_INR[row["type"]], dispatched_at=check_in - timedelta(hours=6),
            expected_arrival_by=check_in,
        )
        db.add(rental)
        db.flush()
        db.add(ConditionLog(rental_id=rental.id, phase="CHECKIN", notes="Given schema row (Tier A).", created_at=check_in))
        db.add(ConditionLog(rental_id=rental.id, phase="CHECKOUT", notes="Given schema row (Tier A).", created_at=check_out))
        for d in range(row["days"]):
            db.add(UsageLog(
                equipment_id=row["id"], rental_id=rental.id, date=check_in + timedelta(days=d),
                engine_hours=row["engine"], idle_hours=row["idle"], fuel_liters=round(row["engine"] * 4.2, 1),
                lat=SITE_COORDS[row["site_id"]][0] if row["site_id"] else None,
                lon=SITE_COORDS[row["site_id"]][1] if row["site_id"] else None,
            ))
        ev.append(db, "EQUIPMENT", row["id"], ev.CHECKED_IN,
                  {"rental_id": rental.id, "site_id": row["site_id"], "operator_id": row["operator"], "seed": "tier_a"},
                  "SYSTEM")
        ev.append(db, "EQUIPMENT", row["id"], ev.CHECKED_OUT, {"rental_id": rental.id, "seed": "tier_a"}, "SYSTEM")

    # -- Synthetic fleet: EQX1008..EQX1060, 53 units in curated demo-ready states -------
    synth_ids = [f"EQX{1008+i}" for i in range(53)]
    plan = (
        ["AVAILABLE_HEALTHY"] * 30 + ["AVAILABLE_GHOST"] * 2 + ["IN_USE_HEALTHY"] * 12
        + ["IN_USE_DEVIATING"] * 3 + ["IN_TRANSIT_HEALTHY"] * 2 + ["IN_TRANSIT_BREACH"] * 1
        + ["OVERDUE"] * 2 + ["IN_SERVICE"] * 1
    )
    # Removing shuffle guarantees even distribution of states across sites (round robin)
    all_sites = list(SITE_COORDS.keys())

    for i, (eq_id, kind) in enumerate(zip(synth_ids, plan)):
        eq_type = TYPES[i % len(TYPES)]
        spec = round(random.uniform(*SPEC_RANGE[eq_type]), 1)
        site_id = all_sites[i % len(all_sites)]
        cid = _site_customer(site_id)
        lat, lon, _ = SITE_COORDS[site_id]
        eq = Equipment(
            id=eq_id, type=eq_type, spec_tonnes=spec, status="AVAILABLE", current_site_id=None,
            day_rate_inr=DAY_RATES_INR[eq_type], total_engine_hours=round(random.uniform(50, 3000), 1),
            last_service_hours=0.0, lat=lat, lon=lon,
            last_source_confirm_at=now, last_human_confirm_at=now, sources_seen_24h=3,
            created_at=now - timedelta(days=random.randint(60, 500)),
        )
        db.add(eq)
        db.flush()

        if kind == "AVAILABLE_HEALTHY":
            continue

        if kind == "AVAILABLE_GHOST":
            eq.last_human_confirm_at = now - timedelta(days=20)
            eq.last_source_confirm_at = now - timedelta(days=20)
            eq.sources_seen_24h = 0
            continue

        if kind == "IN_SERVICE":
            eq.status = "IN_SERVICE"
            eq.total_engine_hours = 520
            eq.last_service_hours = 0
            continue

        operator = random.choice(ops_by_customer[cid])
        req = Request(
            site_id=site_id, equipment_type=eq_type, min_spec_tonnes=spec,
            start_date=now - timedelta(days=30), end_date=now + timedelta(days=30),
            expected_hours_day=8, status="FULFILLED", allocated_equipment_id=eq_id, created_at=now - timedelta(days=30),
        )
        db.add(req)
        db.flush()

        if kind in ("IN_TRANSIT_HEALTHY", "IN_TRANSIT_BREACH"):
            eq.status = "IN_TRANSIT"
            dispatched_days_ago = 3 if kind == "IN_TRANSIT_BREACH" else 0.2
            window_hours = 6 if kind == "IN_TRANSIT_HEALTHY" else 24
            rental = Rental(
                equipment_id=eq_id, site_id=site_id, operator_id=None, request_id=req.id,
                day_rate_inr=eq.day_rate_inr,
                dispatched_at=now - timedelta(days=dispatched_days_ago),
                expected_arrival_by=now - timedelta(days=dispatched_days_ago) + timedelta(hours=window_hours),
            )
            db.add(rental)
            db.flush()
            ev.append(db, "EQUIPMENT", eq_id, ev.DISPATCHED,
                      {"request_id": req.id, "rental_id": rental.id,
                       "expected_arrival_by": rental.expected_arrival_by.isoformat()}, "SYSTEM")
            continue

        # IN_USE_HEALTHY / IN_USE_DEVIATING / OVERDUE all need a live rental + intent + usage
        deviating = kind == "IN_USE_DEVIATING"
        overdue = kind == "OVERDUE"
        check_in_days_ago = random.randint(10, 20) if (deviating or overdue) else random.randint(3, 15)
        check_in_at = now - timedelta(days=check_in_days_ago)
        expected_days = check_in_days_ago - 3 if overdue else random.randint(check_in_days_ago + 5, check_in_days_ago + 20)
        expected_hours_day = 8.0
        job_type = "STANDBY" if (not deviating and not overdue and random.random() < 0.08) else random.choice(JOB_TYPES[:4])

        rental = Rental(
            equipment_id=eq_id, site_id=site_id, operator_id=operator, request_id=req.id,
            check_in_at=check_in_at, expected_return_at=check_in_at + timedelta(days=expected_days),
            check_out_at=None, day_rate_inr=eq.day_rate_inr,
            dispatched_at=check_in_at - timedelta(hours=4), expected_arrival_by=check_in_at,
        )
        db.add(rental)
        db.flush()
        db.add(Intent(rental_id=rental.id, job_type=job_type, expected_hours_day=expected_hours_day,
                       expected_days=expected_days))
        db.add(ConditionLog(rental_id=rental.id, phase="CHECKIN", notes="Seeded demo rental.", created_at=check_in_at))

        eq.status = "OVERDUE" if overdue else "IN_USE"
        eq.current_site_id = site_id
        eq.last_human_confirm_at = check_in_at
        eq.last_source_confirm_at = now
        eq.sources_seen_24h = 3

        for d in range(check_in_days_ago):
            day = check_in_at + timedelta(days=d)
            if deviating:
                actual = expected_hours_day * 0.19
            elif job_type == "STANDBY":
                actual = 0.0
            else:
                actual = expected_hours_day * random.uniform(0.85, 1.05)
            engine_hrs = round(max(0.0, float(np.random.normal(actual, 0.4))), 1)
            idle_hrs = round(max(0.0, 11 - engine_hrs), 1)
            fuel = round(engine_hrs * 4.2, 1)
            db.add(UsageLog(equipment_id=eq_id, rental_id=rental.id, date=day,
                             engine_hours=engine_hrs, idle_hours=idle_hrs, fuel_liters=fuel, lat=lat, lon=lon))
            eq.total_engine_hours += engine_hrs

        ev.append(db, "EQUIPMENT", eq_id, ev.CHECKED_IN,
                  {"rental_id": rental.id, "site_id": site_id, "operator_id": operator}, "SYSTEM")
        ev.append(db, "EQUIPMENT", eq_id, ev.INTENT_DECLARED,
                  {"rental_id": rental.id, "job_type": job_type, "expected_hours_day": expected_hours_day,
                   "expected_days": expected_days}, "SYSTEM")

    db.flush()

    # -- 18 months of request history, per site per type (forecasting + validator) -----
    months = 18
    start = now - timedelta(days=30 * months)
    for site_id in all_sites:
        cid = _site_customer(site_id)
        for eq_type in TYPES:
            typical = round(random.uniform(*SPEC_RANGE[eq_type]), 0)
            for m in range(months):
                month_start = start + timedelta(days=30 * m)
                n_requests = np.random.poisson(1.2)
                for _ in range(n_requests):
                    created = month_start + timedelta(days=random.randint(0, 29), hours=random.randint(0, 23))
                    if created > now:
                        continue
                    spec = typical if random.random() > 0.15 else round(typical * random.uniform(0.7, 0.85))
                    duration = random.randint(7, 30)
                    status = random.choice(["FULFILLED", "FULFILLED", "FULFILLED", "CANCELLED"])
                    db.add(Request(
                        site_id=site_id, equipment_type=eq_type, min_spec_tonnes=spec,
                        start_date=created + timedelta(days=2), end_date=created + timedelta(days=2 + duration),
                        expected_hours_day=round(random.uniform(4, 9), 1), status=status,
                        allocated_equipment_id=None, created_at=created,
                    ))

    # -- A handful of currently OPEN requests, for recovery + recommender demo ---------
    db.add(Request(site_id="S002", equipment_type="Excavator", min_spec_tonnes=14,
                    start_date=now, end_date=now + timedelta(days=14), expected_hours_day=8,
                    status="REQUESTED", created_at=now - timedelta(days=3)))
    db.add(Request(site_id="S004", equipment_type="Bulldozer", min_spec_tonnes=14,
                    start_date=now, end_date=now + timedelta(days=10), expected_hours_day=7,
                    status="REQUESTED", created_at=now - timedelta(days=1)))
    db.add(Request(site_id="S001", equipment_type="Crane", min_spec_tonnes=14,
                    start_date=now, end_date=now + timedelta(days=10), expected_hours_day=7,
                    status="REQUESTED", created_at=now - timedelta(days=2)))

    # -- Historical requests for Forecasting Engine (Addendum A & S6.12) --
    for site_id in SITE_COORDS.keys():
        for eq_type in TYPES:
            # Generate historical demand so pandas has a trend line to extrapolate
            num_requests = random.randint(20, 40)
            for _ in range(num_requests):
                days_ago = random.randint(7, 360)
                req = Request(
                    site_id=site_id, equipment_type=eq_type, min_spec_tonnes=20,
                    start_date=now - timedelta(days=days_ago),
                    end_date=now - timedelta(days=days_ago - random.randint(10, 30)),
                    expected_hours_day=8, status="FULFILLED",
                    created_at=now - timedelta(days=days_ago + random.randint(1, 5))
                )
                db.add(req)
    
    db.commit()


def reset_and_seed():
    from sqlalchemy import text
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    from alembic.config import Config
    from alembic import command
    alembic_cfg = Config("alembic.ini")
    command.upgrade(alembic_cfg, "head")
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables first")
    args = parser.parse_args()

    if args.reset:
        reset_and_seed()
    else:
        # If SQLite and database is empty, initialize tables
        from db import DATABASE_URL
        if DATABASE_URL.startswith("sqlite"):
            from alembic.config import Config
            from alembic import command
            alembic_cfg = Config("alembic.ini")
            command.upgrade(alembic_cfg, "head")
        else:
            enforce_append_only()
        db = SessionLocal()
        try:
            seed(db)
        finally:
            db.close()
    print("Seed complete.")
