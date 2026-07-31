# Smart Rental Tracking System — 5-Hour Build Specification

**Companion to:** *CAT Smart Rental — Complete Project Document* (the "why")
**This document is:** the "what and how". Every table, endpoint, algorithm, screen and hour.

**Rule for the next 5 hours:** if it is not in this document, do not build it. If this document is wrong, fix this document first, then the code.

---

## 0. Scope decisions — read first

### Substituted (same claim, cheaper implementation)

| Original | What we build | Claim preserved |
|---|---|---|
| TimeGPT + FRED API | Pandas seasonal+trend forecaster over synthetic 18-month history, with bias-correction loop and MASE | "Explainable forecasting with a closed correction loop." Forecaster lives behind `forecast(site, type, week)` — TimeGPT swaps in as a 15-line change if we're ahead at H4.5 |
| WebSockets | 5-second polling | "Live dashboard." Visually identical |
| BallTree spatial index | Vectorised numpy haversine | Same output at 60 assets. The index is our stated answer for fleet-scale |
| PostgreSQL | SQLite | Zero infra setup, three devs iterate independently. One-line switch — `DATABASE_URL` — and SQLAlchemy is unchanged |
| JWT auth | Role selector on landing screen, role passed as header | Access matrix still enforced server-side |
| Alembic | `Base.metadata.create_all()` | Schema frozen at H0; no migration need in 5 hours |

### Deferred to H4.5 if ahead (in priority order)
1. Photo capture at check-in/out
2. TimeGPT swap-in behind the existing forecast interface
3. Site Manager anonymised benchmarks
4. Dismissal-driven threshold auto-tuning (the dismiss button and reason capture **do** ship — only the tuning loop is deferred)

### Nothing else is cut. All seven outcomes and all five differentiators ship.

### One model correction from the master doc
`FLAGGED` is **not** a machine state — it is a derived attribute (an asset has open flags or it doesn't). Making it a state creates ambiguity: a flagged in-use machine is still in use. **Six states only:**

```
AVAILABLE · ALLOCATED · IN_TRANSIT · IN_USE · OVERDUE · IN_SERVICE
```

---

## 1. Tech stack — final, and why each line

| Layer | Choice | One-sentence justification (say this if asked) |
|---|---|---|
| Backend | FastAPI (Python 3.11) | Pydantic rejects a check-in missing `operator_id` at the boundary, before it can corrupt the event log; OpenAPI docs are generated free, which is our API deliverable |
| ORM | SQLAlchemy 2.0 (sync) | Sync is simpler to debug under time pressure and we have no concurrency load |
| DB | SQLite (`rental.db`) | Zero infra so three people iterate in parallel; `DATABASE_URL` switches to Postgres unchanged |
| Scheduler | APScheduler (in-process) | Runs the simulator tick and the detector sweep; no Redis/Celery to justify at this scale |
| Analytics | pandas + numpy | Every computation is arithmetic a dealer could verify by hand — that is the point of this product |
| Frontend | React 18 + Vite + Tailwind | Two role-scoped dashboards over one component library |
| Charts | Recharts | Bar and line only; nothing exotic |
| HTTP | `fetch` + a 5s `useInterval` | No axios, no react-query — one fewer dependency to explain |
| Seed | Faker + numpy random | Synthetic data is declared Tier C |
| Tests | pytest — **state machine only** | The one module that is expensive to fix later |

**Deliberately excluded:** Kafka, Spark, Celery, Redis, microservices, socket.io, deep learning, external APIs on the demo path.

---

## 2. Repository layout

```
cat-rental/
├── backend/
│   ├── main.py                 # FastAPI app, CORS, router mounting, startup hooks
│   ├── db.py                   # engine, SessionLocal, get_db
│   ├── models.py               # ALL SQLAlchemy models          ← A, frozen H0
│   ├── schemas.py              # ALL Pydantic request/response   ← A, frozen H0
│   ├── events.py               # append(), replay(), EventType   ← A
│   ├── state_machine.py        # TRANSITIONS, can_transition()   ← A
│   ├── seed.py                 # 60 assets + 18mo history        ← A
│   ├── simulator.py            # usage ticks, pings, scans       ← A
│   ├── config.py               # thresholds, rates, weights      ← shared
│   ├── routers/
│   │   ├── lifecycle.py        # requests, dispatch, checkin/out ← A
│   │   ├── fleet.py            # equipment, fleet state, time-travel ← A
│   │   ├── detection.py        # flags, trust, exposure, alerts  ← B
│   │   └── decision.py         # dashboard, recovery, recs, reports, forecast ← C
│   ├── engine/
│   │   ├── plugins.py          # DetectorPlugin base + REGISTRY  ← B
│   │   ├── signatures.py       # Layer 1                         ← B
│   │   ├── intent.py           # Layer 2                         ← B
│   │   ├── contradiction.py    # Layer 3                         ← B
│   │   ├── overdue.py          # tiered alerts + overrun         ← B
│   │   ├── service.py          # service-due alerts              ← B
│   │   ├── trust.py            # trust score                     ← B
│   │   ├── cost.py             # exposure                        ← B
│   │   ├── recovery.py         # Idle Capital Recovery           ← C
│   │   ├── recommend.py        # filter + score                  ← C
│   │   ├── validate.py         # request deviation               ← C
│   │   ├── reports.py          # summaries                       ← C
│   │   └── forecast.py         # forecast + bias loop            ← C
│   └── tests/test_state_machine.py                               ← A
└── frontend/
    ├── src/
    │   ├── App.jsx             # router + role context           ← C
    │   ├── api.js              # fetch wrapper + useInterval     ← C, frozen H0.5
    │   ├── components/         # Card, Badge, TrustBar, FlagRow, Money ← C
    │   └── pages/
    │       ├── RoleSelect.jsx                                    ← C
    │       ├── DealerDashboard.jsx                               ← C
    │       ├── FleetList.jsx / EquipmentDetail.jsx               ← C
    │       ├── RequestInbox.jsx                                  ← A
    │       ├── Recovery.jsx / Reports.jsx / Forecast.jsx         ← C
    │       ├── SiteDashboard.jsx                                 ← C
    │       ├── RaiseRequest.jsx                                  ← A
    │       └── CheckInOut.jsx                                    ← A
```

**Ownership rule:** you may **read** any file. You may only **write** files marked with your letter. Cross-file needs go through the API contract in §5.

---

## 3. Data model — frozen at H0, nobody changes it after

```python
# models.py  — OWNER: A. Do not edit after H0 without telling both others.

class Customer(Base):
    id, name

class Site(Base):
    id, customer_id, name
    lat, lon                    # real coords, Tier B
    radius_km = 2.0             # presence boundary

class Operator(Base):
    id, name, customer_id

class Equipment(Base):
    id                          # "EQX1001"
    type                        # Excavator | Bulldozer | Crane | Grader
    spec_tonnes                 # 16, 20, 25...
    status                      # the 6 states
    current_site_id             # nullable — NULL is the unaccounted signal
    day_rate_inr                # Tier C, declared
    total_engine_hours          # lifetime, drives service-due
    last_service_hours          # lifetime hours at last service
    lat, lon                    # last known position
    last_source_confirm_at      # any automated source
    last_human_confirm_at       # check-in/out or manual entry only
    sources_seen_24h            # int 0-3, for trust

class Request(Base):
    id, site_id, equipment_type, min_spec_tonnes
    start_date, end_date
    expected_hours_day          # what they say they'll use it for
    status                      # REQUESTED | ALLOCATED | DISPATCHED | FULFILLED | CANCELLED
    allocated_equipment_id
    validation_note             # C4 writes here
    created_at

class Rental(Base):
    id, equipment_id, site_id, operator_id, request_id
    check_in_at                 # RENTAL START  ← hotel convention
    expected_return_at
    check_out_at                # RENTAL END, nullable
    day_rate_inr
    dispatched_at, expected_arrival_by   # transit window

class Intent(Base):             # the differentiator — one row per rental
    id, rental_id
    job_type                    # EXCAVATION | LOADING | GRADING | HAULING | STANDBY
    expected_hours_day
    expected_days

class UsageLog(Base):
    id, equipment_id, rental_id, date
    engine_hours, idle_hours, fuel_liters, lat, lon

class ConditionLog(Base):
    id, rental_id, phase         # CHECKIN | CHECKOUT
    notes, created_at

class Flag(Base):
    id, equipment_id, rental_id
    flag_type                    # see §6.1
    diagnosis                    # human sentence
    action                       # what to do
    severity                     # CRITICAL | HIGH | MEDIUM | LOW
    exposure_inr                 # ranking key
    evidence                     # JSON: the numbers behind it
    audience                     # DEALER | SITE_MANAGER | BOTH
    status                       # OPEN | DISMISSED | RESOLVED
    dismissed_reason             # EXPECTED | HANDLED | INCORRECT
    created_at

class Forecast(Base):
    id, site_id, equipment_type, week_start
    predicted_units, actual_units, error, corrected_units, created_at

class Event(Base):               # append-only. NEVER update or delete.
    id, entity_type, entity_id, event_type
    payload                      # JSON text
    actor_role                   # DEALER | SITE_MANAGER | SYSTEM
    created_at
```

**Event types (frozen):**
```
REQUEST_RAISED · REQUEST_VALIDATED · ALLOCATED · DISPATCHED
LOCATION_PING · CHECKPOINT_SCAN · CHECKED_IN · INTENT_DECLARED
CONDITION_LOGGED · USAGE_LOGGED · CHECKED_OUT
FLAG_RAISED · FLAG_DISMISSED · FORECAST_MADE · FORECAST_ERROR
```

**Never computed-and-stored — always derived on read:** utilisation ratio, intent deviation, trust score, exposure. Storing them creates a second source of truth that drifts, which is the exact bug this product is about.

---

## 4. Config — one file, all magic numbers

```python
# config.py — every threshold lives here. Judges will ask "why that number?"
#             Having them in one tunable file is the answer.

DAY_RATES_INR = {"Excavator": 18000, "Bulldozer": 22000, "Crane": 35000, "Grader": 14000}
WAIT_COST_PER_DAY_INR = 25000      # customer-side cost of a stalled site

UNDERUTIL_RATIO       = 0.40       # engine/(engine+idle) below this = weak
INTENT_DEVIATION_FLAG = 0.50       # 50% below declared need
MIN_DAYS_BEFORE_FLAG  = 3          # short idle = phase gap, not a problem
ZERO_ENGINE_EPS       = 0.5

TRUST_DECAY_HOURS     = 168        # human confirmation fully decays over 7 days
TRUST_GHOST_THRESHOLD = 0.40       # below this, an AVAILABLE unit is unverified
TRUST_CONTRADICTION_PENALTY = 0.40

TRANSIT_WINDOW_HOURS  = {"SAME_CITY": 6, "REGIONAL": 24, "LONG_HAUL": 48}
OVERDUE_TIERS_DAYS    = [7, 2, 0]
OVERRUN_MARGIN        = 1.10       # predicted need >110% of contract = flag

SERVICE_INTERVAL_HOURS = 500
SERVICE_WARN_HOURS     = 50

REC_WEIGHTS = {"freshness": 0.25, "historical_util": 0.30, "proximity": 0.25, "trust": 0.20}
REQUEST_DEVIATION_THRESHOLD = 0.15
```

---

## 5. API contract — **FROZEN AT H0:45**

Every response shape below is a promise. If you need a field that isn't here, message the group before adding it.

### Person A — lifecycle & fleet

```
POST   /api/requests                      → {request_id, status, validation_note}
GET    /api/requests?status=REQUESTED     → [Request]
POST   /api/requests/{id}/allocate        {equipment_id} → {ok, status}
POST   /api/requests/{id}/dispatch        → {ok, expected_arrival_by}
POST   /api/equipment/{id}/checkin        {operator_id, site_id, job_type,
                                           expected_hours_day, expected_days,
                                           condition_notes} → {ok, rental_id}
POST   /api/equipment/{id}/checkout       {condition_notes} → {ok, rental_days}
POST   /api/equipment/{id}/usage          {engine_hours, idle_hours, fuel_liters}
GET    /api/equipment?role=&site_id=      → [EquipmentView]
GET    /api/equipment/{id}                → EquipmentDetail
GET    /api/fleet/state?at=<iso>          → [EquipmentView]   # time travel
```

**`EquipmentView` — the single most-used shape in the system:**
```json
{
  "id": "EQX1001", "type": "Excavator", "spec_tonnes": 20,
  "status": "IN_USE", "site_id": "S003", "site_name": "Bhiwandi Yard",
  "operator_id": "OP101", "customer_id": "C002",
  "lat": 19.29, "lon": 73.06, "day_rate_inr": 18000,
  "engine_hours_day": 1.5, "idle_hours_day": 10.0,
  "utilisation": 0.13,
  "intent": {"job_type": "EXCAVATION", "expected_hours_day": 8, "expected_days": 15},
  "intent_deviation": 0.81,
  "rental_days_elapsed": 15, "expected_return_at": "2025-04-16T00:00:00",
  "trust_score": 0.42,
  "open_flags": 2, "exposure_inr": 112500
}
```

### Person B — detection
```
GET    /api/flags?role=&site_id=          → [Flag]  (sorted exposure DESC)
POST   /api/flags/{id}/dismiss            {reason} → {ok}
GET    /api/exposure?role=&site_id=       → {total_inr, by_type:{...}, count}
GET    /api/alerts?role=&site_id=         → [Alert]  (overdue tiers + overrun)
GET    /api/trust/{equipment_id}          → {score, components:{...}}
POST   /api/detect/run                    → {flags_raised}   # manual sweep, demo control
```

**`Flag`:**
```json
{"id": 41, "equipment_id": "EQX1001", "flag_type": "INTENT_DEVIATION",
 "diagnosis": "Declared 8 hrs/day at check-in. Running 1.5 hrs/day. 81% below declared need.",
 "action": "Reallocate or confirm with customer",
 "severity": "HIGH", "exposure_inr": 112500,
 "evidence": {"declared": 8, "actual": 1.5, "days": 15, "idle_hours_total": 150},
 "audience": "DEALER", "status": "OPEN", "created_at": "..."}
```

### Person C — decision
```
GET    /api/dashboard?role=&site_id=      → {exposure, decisions:[Flag], healthy_count, fleet_summary}
GET    /api/recovery                      → [RecoveryProposal]
GET    /api/recommendations?request_id=   → {candidates:[...], filtered_out_count}
POST   /api/requests/validate             {site_id, type, spec} → {ok, note}
GET    /api/reports/summary?role=&site_id= → {by_site, by_type, downtime_by_cause}
GET    /api/forecast                      → [ForecastRow]
```

**`RecoveryProposal` — the flagship output:**
```json
{"equipment_id": "EQX1001", "type": "Excavator",
 "current_site": "S003", "utilisation": 0.13, "intent_deviation": 0.81,
 "idle_cost_accrued_inr": 112500,
 "matched_request_id": 7, "matched_site": "S002", "distance_km": 41.2,
 "request_age_days": 3, "wait_days_saved": 3,
 "recovery_value_inr": 187500,
 "rationale": "81% below declared need for 15 days. S002 has an open Excavator request raised 3 days ago, 41 km away."}
```

---

## 6. Algorithms — exact specifications

### 6.1 Detection Layer 1 — signature classifier (B)

```python
# engine/signatures.py
FLAG_TYPES = ["UNACCOUNTED", "GHOST_INVENTORY", "BREAKDOWN_OR_OVERORDER",
              "UNDERUTILISED", "UNTRACKED_OPERATOR", "INTENT_DEVIATION",
              "POSSIBLE_LOSS", "ARRIVED_UNCONFIRMED", "RETURNED_BUT_RUNNING",
              "TRANSIT_BREACH", "OVERDUE", "PREDICTED_OVERRUN", "SERVICE_DUE"]

def classify(eq, rental, intent, usage, trust, days):
    e, i = usage.avg_engine, usage.avg_idle

    # ghost inventory — the AVAILABLE pool nobody else watches
    if eq.status == "AVAILABLE" and trust < TRUST_GHOST_THRESHOLD:
        return ("GHOST_INVENTORY", "CRITICAL",
                f"Recorded available but unconfirmed at yard for {hrs}h.",
                "Confirm physically before offering to a customer")

    # unaccounted — the EQX1002 / EQX1007 signature
    if eq.status in ("IN_USE","OVERDUE") and (not eq.current_site_id
                                              or not rental or not rental.operator_id):
        return ("UNACCOUNTED", "CRITICAL",
                "On hire with no site and/or no operator assigned. Never ran.",
                "Locate immediately")

    if e < ZERO_ENGINE_EPS and i < ZERO_ENGINE_EPS:
        return ("UNACCOUNTED", "CRITICAL", "No engine and no idle hours recorded.", "Locate")

    # SUPPRESSIONS — this is why our false-positive rate is low
    if intent and intent.job_type == "STANDBY":
        return None                                   # declared standby is not a fault
    if e < ZERO_ENGINE_EPS and days < MIN_DAYS_BEFORE_FLAG:
        return None                                   # awaiting project phase

    if e < ZERO_ENGINE_EPS and days >= MIN_DAYS_BEFORE_FLAG:
        return ("BREAKDOWN_OR_OVERORDER", "HIGH",
                f"Zero engine hours for {days} days with operator and site assigned.",
                "Service check or confirm the unit is still needed")

    if e > 4 and not rental.operator_id:
        return ("UNTRACKED_OPERATOR", "MEDIUM",
                "Machine working with no operator assigned.", "Assign operator at site")

    util = e / (e + i) if (e+i) else 0
    if util < UNDERUTIL_RATIO and days >= MIN_DAYS_BEFORE_FLAG:
        return ("UNDERUTILISED", "MEDIUM",
                f"Utilisation {util:.0%} over {days} days.", "Consider reallocation")
    return None
```

> **Duration is a discriminating field, not decoration.** Zero engine hours for two days is a phase gap; for two weeks it is a breakdown. This is what "use the *historical* data" means in practice — a current-values table cannot answer *how long has this been true*.

### 6.2 Layer 2 — intent deviation (B)

```python
def evaluate(eq, rental, intent, usage, days):
    if not intent or intent.job_type == "STANDBY": return None
    if days < MIN_DAYS_BEFORE_FLAG: return None
    dev = 1 - (usage.avg_engine / intent.expected_hours_day)
    if dev < INTENT_DEVIATION_FLAG: return None
    idle_total = usage.total_idle
    exposure = idle_total * (eq.day_rate_inr / 24)
    return Flag("INTENT_DEVIATION", "HIGH",
        f"Declared {intent.expected_hours_day} hrs/day at check-in. "
        f"Running {usage.avg_engine:.1f}. {dev:.0%} below declared need.",
        "Reallocate, or confirm with the customer whether the unit is still required",
        exposure, evidence={...})
```

**This is the feature.** No threshold to defend — the number came from the customer.

### 6.3 Layer 3 — cross-source contradiction (B)

```python
def haversine_km(lat1, lon1, lat2, lon2):   # vectorised in recovery.py
    R=6371; p1,p2=radians(lat1),radians(lat2)
    dp=radians(lat2-lat1); dl=radians(lon2-lon1)
    a=sin(dp/2)**2+cos(p1)*cos(p2)*sin(dl/2)**2
    return 2*R*asin(sqrt(a))

# 1. POSSIBLE_LOSS — the demo's money shot
if rental and not rental.check_out_at:
    if haversine_km(eq.lat, eq.lon, site.lat, site.lon) > site.radius_km * 2:
        → CRITICAL "Location shows the machine {d} km from its assigned site,
                    but no check-out has been logged."
                   "Contact site manager and confirm the machine's whereabouts"
        exposure = eq.day_rate_inr * 3      # 3 days assumed to locate

# 2. ARRIVED_UNCONFIRMED — the most common form of 'lost'
if last CHECKPOINT_SCAN at site > 6h ago and no CHECKED_IN since:
    → HIGH "Automated scan confirmed arrival {h}h ago. No human check-in logged."
           "Site manager must confirm and assign an operator"
    audience = BOTH

# 3. RETURNED_BUT_RUNNING
if rental.check_out_at and latest usage.date > rental.check_out_at:
    → HIGH "Return recorded, but usage is still being reported."
           "Verify the return and correct billing"

# 4. TRANSIT_BREACH  (A detects, B raises)
if eq.status=="IN_TRANSIT" and now > rental.expected_arrival_by:
    → CRITICAL "Dispatched {h}h ago, expected within {w}h, arrival not confirmed."
    audience = BOTH
```

**Each of these needs two sources. None is derivable from one.** That is the answer to "what did you engineer?"

### 6.4 Trust score (B)

```python
def trust(eq, has_open_contradiction):
    h = hours_since(eq.last_human_confirm_at or eq.created_at)
    recency      = max(0.0, 1 - h / TRUST_DECAY_HOURS)
    agreement    = min(eq.sources_seen_24h, 3) / 3
    completeness = sum([bool(eq.current_site_id), bool(operator), bool(intent)]) / 3
    score = 0.40*recency + 0.30*agreement + 0.30*completeness
    if has_open_contradiction: score -= TRUST_CONTRADICTION_PENALTY
    return round(max(0.0, min(1.0, score)), 2)
```

Runs on **every** asset including `AVAILABLE` ones — that is the ghost-inventory fix, and it is what the recommender filters on.

### 6.5 Cost / exposure (B)

```python
idle_cost        = total_idle_hours * (day_rate / 24)
overdue_cost     = days_past_return * day_rate
unaccounted_cost = days_since_last_confirm * day_rate
opportunity_cost = wait_days_at_matched_site * WAIT_COST_PER_DAY_INR   # C's recovery only

fleet_exposure = Σ(exposure_inr of OPEN flags)   ← the dashboard headline
```

### 6.6 Overdue tiers + overrun prediction (B)

```python
days_left = (rental.expected_return_at - now).days
if days_left == 7: tier="T-7", audience=SITE_MANAGER, "Returning on schedule?"
if days_left == 2: tier="T-2", audience=BOTH, "Action required: extend, return or reallocate"
if days_left == 0: tier="T-0", audience=BOTH
if days_left <  0: tier="OVERDUE", audience=DEALER,
                   exposure = -days_left * day_rate

# Overrun prediction — fires long before any of the above
declared_total = intent.expected_hours_day * intent.expected_days
if usage.avg_engine > 0:
    days_needed = declared_total / usage.avg_engine
    if days_needed > contracted_days * OVERRUN_MARGIN:
        → "At the current pace this job needs ~{days_needed:.0f} days
           against {contracted_days} contracted. Overrun likely."
          "Pre-negotiate an extension now"
```

### 6.7 Service alerts (B)

```python
since = eq.total_engine_hours - eq.last_service_hours
if since >= SERVICE_INTERVAL_HOURS:            → HIGH  "Service overdue by {x}h"
elif since >= SERVICE_INTERVAL_HOURS - SERVICE_WARN_HOURS: → LOW "Service due in {y}h"
# Feeds C3's hard filter: a due-for-service unit is never recommended.
```

### 6.8 Idle Capital Recovery Engine (C) — the flagship

```python
# engine/recovery.py
def recovery_proposals(db):
    under = [e for e in in_use_assets(db)
             if intent_deviation(e) >= INTENT_DEVIATION_FLAG
             and days_elapsed(e) >= MIN_DAYS_BEFORE_FLAG]
    open_reqs = db.query(Request).filter(Request.status=="REQUESTED").all()
    out = []
    for e in under:
        cands = [r for r in open_reqs
                 if r.equipment_type == e.type and r.min_spec_tonnes <= e.spec_tonnes]
        if not cands: continue
        # vectorised haversine over candidate sites
        d = haversine_vec(e.lat, e.lon, [c.site.lat for c in cands],
                                        [c.site.lon for c in cands])
        j = int(np.argmin(d))
        r = cands[j]
        wait_days   = (now - r.created_at).days
        idle_cost   = total_idle_hours(e) * (e.day_rate_inr/24)
        recovery    = idle_cost + wait_days * WAIT_COST_PER_DAY_INR
        out.append(RecoveryProposal(..., distance_km=round(d[j],1),
                                    wait_days_saved=wait_days,
                                    recovery_value_inr=int(recovery),
                                    rationale=f"{dev:.0%} below declared need for {days} days. "
                                              f"{r.site.name} has an open {e.type} request "
                                              f"raised {wait_days} days ago, {d[j]:.0f} km away."))
    return sorted(out, key=lambda p: -p.recovery_value_inr)
```

Say if asked about scale: *"vectorised haversine is O(n·m), fine at 60 assets; at fleet scale this becomes a BallTree haversine index at O(log n) per query — a data structure change, not a model change."*

### 6.9 Recommendation engine (C)

```python
# STAGE 1 — HARD FILTER. Build and test this before the scoring.
candidates = [e for e in fleet if
    e.type == req.equipment_type and
    e.status == "AVAILABLE" and                       # never a rented machine
    e.spec_tonnes >= req.min_spec_tonnes and
    not service_due(e) and                            # never a due-for-service unit
    trust(e) >= TRUST_GHOST_THRESHOLD]                # never an unverified unit ← ghost fix
filtered_out_count = len(same_type_fleet) - len(candidates)   # show this in the UI

# STAGE 2 — weighted score, all factors min-max normalised to 0..1
score = (0.25*norm(-e.total_engine_hours)      # fresher machine
       + 0.30*norm(historical_util[e.type, req.site_id])   # predicted fit at THIS site
       + 0.25*norm(-distance_km)               # real geospatial proximity
       + 0.20*trust(e))
return top 3
```

`historical_util` is `usage_logs.groupby(['type','site_id']).utilisation.mean()` — no invented job-type labels, derived only from columns we have. **Weights live in `config.py` so we can retune live if a judge asks "what if proximity mattered more?"**

### 6.10 Request validator (C)

```python
hist = past_requests[(site_id==s) & (equipment_type==t)]
if len(hist) >= 3:
    typical = hist.min_spec_tonnes.median()        # median: robust to outlier jobs
    if abs(req.spec - typical)/typical > REQUEST_DEVIATION_THRESHOLD:
        note = (f"{site.name} typically requests {typical:.0f}t for {t} jobs. "
                f"You requested {req.spec}t. Confirm?")
```
Runs at `POST /api/requests`, stored on the request, shown to the dealer at allocation.

### 6.11 Downtime attribution (C — feeds reports)

Every day of every rental is tagged exactly once:

```python
def downtime_cause(day, intent, usage, flags):
    if intent.job_type == "STANDBY":                  return "DECLARED_STANDBY"   # not downtime
    if usage.engine_hours >= 1:                       return "PRODUCTIVE"
    if service_flag_open_on(day):                     return "AWAITING_SERVICE"
    if day - checkin_date < MIN_DAYS_BEFORE_FLAG:     return "AWAITING_PHASE"
    if not rental.operator_id:                        return "UNASSIGNED"
    return "IDLE_UNEXPLAINED"

# Site downtime, separately:
site_downtime_days = (dispatched_at - request.created_at).days + transit_overrun_days
```

Report line: *"14 downtime days — 9 awaiting service, 3 site delay from late dispatch, 2 declared standby (not downtime)."* Three corrective actions, three owners.

### 6.12 Forecasting (C)

```python
# engine/forecast.py — ONE swappable function. TimeGPT drops in here at H4.5.
def forecast_units(hist_df, site_id, eq_type, week):
    s = hist_df[(hist_df.site_id==site_id)&(hist_df.equipment_type==eq_type)]
    s = s.set_index("week").units.asfreq("W", fill_value=0)
    seasonal = s.get(week - pd.DateOffset(weeks=52), s.mean())
    trend    = s.tail(4).mean()
    raw      = 0.6*seasonal + 0.4*trend
    bias     = (s - s.shift(1)).tail(8).mean()          # rolling bias correction
    return max(0, round(raw + bias))

# Closed loop, as events (no new architecture):
# FORECAST_MADE → actual REQUEST_RAISED arrive → FORECAST_ERROR(delta)
# → next call's bias term absorbs it.

# MASE, not MAPE — many zero-demand weeks would divide-by-zero MAPE
mase = mae(pred, actual) / mae(naive_lag1, actual)
```

Output row:
```
Site S003 · Excavator · week of 12 Aug · confidence medium
2 units likely required. Last week forecast 4, actual 6 (−2).
Corrected forecast: 5 ↑
1 unit at 13% utilisation within 41 km → pre-positioning saves ~3 days wait.
```

### 6.13 Simulator (A)

Runs every **20 seconds** (= 1 simulated day) via APScheduler:

```python
for eq in IN_USE:
    intent = eq.rental.intent
    base   = intent.expected_hours_day
    if eq.id in DEMO_UNDERUSED:  actual = base * 0.19   # staged deviation
    else:                        actual = base * random.uniform(0.85, 1.05)
    engine = round(max(0, np.random.normal(actual, 0.4)), 1)
    idle   = round(max(0, 11 - engine + np.random.normal(0,0.5)), 1)
    write USAGE_LOGGED; eq.total_engine_hours += engine

for eq in IN_USE + IN_TRANSIT:
    jitter position slightly; write LOCATION_PING
    eq.last_source_confirm_at = now; eq.sources_seen_24h = min(3, +1)

with p=0.3 for each on-site asset: write CHECKPOINT_SCAN

# Demo injectors, CLI/endpoint triggered:
POST /api/sim/inject/loss/{eq_id}      # teleport 60 km off-site, no check-out
POST /api/sim/inject/arrival/{eq_id}   # checkpoint scan, no check-in
POST /api/sim/advance?days=N           # fast-forward for overdue/forecast beats
```

**`/api/sim/advance` is not a gimmick — it is how you demo a T-2 alert without waiting two days.**

---

## 7. UX structure

### Navigation

```
/                       Role select  →  "I'm a Dealer" | "I'm a Site Manager"
                                        (SM also picks which site)

DEALER                                  SITE MANAGER
/dealer                Decision Queue   /site               My Site
/dealer/fleet          Fleet            /site/checkin       Check In / Out
/dealer/requests       Requests         /site/request       Raise Request
/dealer/recovery       Recovery ₹       /site/alerts        My Alerts
/dealer/reports        Reports
/dealer/forecast       Forecast
/dealer/equipment/:id  Detail
```

### Screen 1 — Dealer Decision Queue *(the screen that wins or loses this)*

```
┌──────────────────────────────────────────────────────────────────┐
│  ₹4,82,000 exposed across 60 assets        [⏱ View fleet as of…] │   ← headline is MONEY
│  7 decisions pending · 53 assets healthy                          │
├──────────────────────────────────────────────────────────────────┤
│ 🔴 CRITICAL  EQX1007 · Excavator            ₹1,26,000            │
│    Location shows the machine 61 km from S004 with no check-out   │   ← cause
│    logged. Last human confirmation 4 days ago.                    │
│    Trust ▓▓░░░░░░░░ 18%                                           │   ← how much we trust it
│    → Contact site manager and confirm whereabouts                 │   ← action
│    [Take action]  [Dismiss ▾]                                     │
├──────────────────────────────────────────────────────────────────┤
│ 🟠 HIGH  EQX1001 · Excavator                ₹1,12,500            │
│    Declared 8 hrs/day at check-in. Running 1.5. 81% below         │
│    declared need, 15 days.                                        │
│    ⤷ S002 has an open Excavator request, 41 km away.              │
│      Reallocating recovers ₹1,87,500 and ~3 days of wait.         │   ← the flagship, inline
│    [View proposal]  [Dismiss ▾]                                   │
├──────────────────────────────────────────────────────────────────┤
│ 🟡 MEDIUM  EQX1004 …                                              │
├──────────────────────────────────────────────────────────────────┤
│  ▸ 53 healthy assets                                    [expand]  │   ← collapsed by default
└──────────────────────────────────────────────────────────────────┘
```

Empty state, when nothing is flagged:
> **All clear.** 60 assets, ₹0 exposed. Last checked 12 seconds ago.

Dismiss menu: `Expected · Already handled · Incorrect` → `POST /api/flags/{id}/dismiss`.

**Rules for this screen:** money before counts; every row has cause + action + ₹; healthy collapsed; never sort by ID; never show a number a dealer can't act on.

### Screen 2 — Check In / Out *(mobile-first, under 30 seconds)*

```
┌───────────────────────────┐
│  Check In                 │
│  ┌─────────────────────┐  │
│  │  [ 📷 Scan QR/RFID ] │  │   → all three paths write the same event
│  │   or type ID         │  │
│  └─────────────────────┘  │
│  EQX1004 · Excavator 20t  │
│                           │
│  Operator *               │   ← submit is DISABLED until set
│  [ OP106            ▾ ]   │
│                           │
│  ─── What is it for? ───  │   ← THE DIFFERENTIATOR. 3 taps.
│  Job type                 │
│  [Excavation][Loading]    │
│  [Grading][Hauling]       │
│  [Standby]                │
│  Expected hrs/day  [ 8 ]  │
│  Expected days     [ 14]  │
│                           │
│  Condition notes          │
│  [ ......................] │
│                           │
│  [    Confirm Check In  ] │
└───────────────────────────┘
```

After submit: **"Checked in. Trust 94%."** — the user sees their action move the number. That is the whole reciprocity argument made visible in one line.

Check-out reuses the shape, and shows the check-in condition note beside the new one.

### Screen 3 — Recovery Opportunities

One card per proposal, sorted by recovery value:

```
EQX1001 · Excavator 20t · currently at S003
Declared 8 hrs/day · running 1.5 · 81% below · 15 days
Idle cost accrued            ₹1,12,500
S002 open request (3 days)    41 km
Wait recovered                 3 days   ₹75,000
─────────────────────────────────────
Total recovery value         ₹1,87,500
[Propose reallocation]  [Contact customer]  [Dismiss]
```

### Screen 4 — Site Manager home
Their assets only. Trust badge per machine. Their alerts (return approaching, unconfirmed arrival, missing operator). **No** fleet data, **no** forecast, **no** other customers, **no** commercial judgements about their employer.

### Screen 5 — Requests (dealer)
Pending list → each shows the validator note if any → `[See recommendations]` opens the top-3 with `"9 units filtered out: 6 rented, 2 due for service, 1 unverified at yard"` shown underneath. That single line demonstrates the hard filter working.

### Component vocabulary (build once, H1)
`<Money>` ₹ formatting · `<TrustBar>` 0–1 bar + % · `<SeverityDot>` · `<FlagCard>` · `<StatCard>` · `<EmptyState>`

---

## 8. Hour-by-hour plan

### H0 → H0:45 — all three together, nobody codes alone
1. `models.py` typed out on one screen, all three agreeing. **Frozen.**
2. `schemas.py` response shapes from §5. **Frozen.**
3. `config.py` with all thresholds.
4. Repo pushed; everyone runs `create_all()` + a 5-row seed and gets a `/api/equipment` 200.

**Do not proceed until all three have the API returning data locally.**

### H0:45 → H2:00

| A | B | C |
|---|---|---|
| `events.py` append/replay | `plugins.py` registry + `Flag` writer | `App.jsx`, routing, role context |
| `state_machine.py` + pytest | `trust.py` (needed by everyone) | `api.js` + `useInterval(5s)` |
| `seed.py`: 60 assets, 6 sites, **18 months of request history**, the 7 real rows preserved verbatim | `signatures.py` (Layer 1) | Component vocabulary |
| `POST /requests`, `/allocate`, `/dispatch` | `cost.py` exposure | Decision Queue skeleton on real `/api/flags` |

**H2:00 checkpoint (5 min, all three):** seed runs, flags appear, dashboard renders them.

### H2:00 → H3:15

| A | B | C |
|---|---|---|
| **Check-in with intent capture** (the screen) | `intent.py` (Layer 2) | Decision Queue complete: headline, collapse, dismiss |
| Check-out + condition | `contradiction.py` (Layer 3) | `recovery.py` + Recovery screen |
| `simulator.py` + `/api/sim/*` injectors | `overdue.py` tiers + overrun | Site Manager dashboard |
| `IN_TRANSIT` + arrival window | `service.py` | |

**H3:15 checkpoint:** check in a machine → it appears in use → simulator ticks → intent-deviation flag fires → it shows on the dashboard **with a recovery proposal attached.** If that chain works, you have a product.

### H3:15 → H4:15

| A | B | C |
|---|---|---|
| `/api/fleet/state?at=` time travel | `/api/detect/run` sweep on scheduler | `recommend.py` — **filter first, test it, then score** |
| Request/dispatch UI | Audience scoping (dealer vs SM) | `validate.py` + wire into request form |
| `/api/sim/advance` | Alert centre feed | `reports.py` + 3 Recharts |
| | | `forecast.py` + forecast screen |

### H4:15 → H4:45 — integration freeze
- **No new features.** Bug fixes only.
- Seed reset script: `python -m backend.seed --reset` returns a known-good state in <10s.
- Walk §9 end to end twice.
- Screenshot every screen (insurance against a live failure).

### H4:45 → H5:00 — rehearse
Two full run-throughs. Time it. Whoever built a beat narrates that beat.

---

## 9. Demo run sheet

| # | Action | Who narrates | What it proves |
|---|---|---|---|
| 1 | SM raises request: Excavator 16t, S002, 14 days | A | Request workflow |
| 2 | Validator: *"S002 typically requests 20t… confirm?"* | C | Pain point 8, caught pre-dispatch |
| 3 | Dealer opens recommendations — **"9 filtered out: 6 rented, 2 due service, 1 unverified"** | C | Availability + trust as hard filter |
| 4 | Allocate + dispatch → `IN_TRANSIT` | A | State machine |
| 5 | `POST /api/sim/advance?days=1` → **transit breach** on both dashboards | A | Loss detection in the gap the schema has no column for |
| 6 | SM checks in: operator, **intent 8 hrs/day**, condition → **"Trust 94%"** | A | The differentiator + reciprocity, visible |
| 7 | Simulator ticks → **"81% below declared need"** | B | No arbitrary threshold — their own number |
| 8 | Recovery card: **"₹1,87,500 · 3 days wait saved · 41 km"** | C | **Flagship.** Diagnosis → transaction |
| 9 | `inject/loss` → **POSSIBLE_LOSS** tops the queue by cost | B | Contradiction: derivable from no single source |
| 10 | Dismiss a MEDIUM flag with a reason | B | Learning loop, alert-fatigue discipline |
| 11 | `advance?days=5` → **T-2 alert + predicted overrun** | B | *Well before*, not after |
| 12 | Check-out → value ledger closes; forecast updates with correction | A/C | Full lifecycle |
| 13 | **Time travel to step 4** — what the dealer knew when they allocated | A | Event sourcing |

Beats **7, 8, 9** are what they will remember. If time collapses, cut 12 and 2 — never 7, 8 or 9.

---

## 10. Definition of done

**Backend**
- [ ] All 6 states; every transition guarded; pytest green
- [ ] Events append-only — no `UPDATE`/`DELETE` path exists in code
- [ ] Check-in **rejects** a missing `operator_id` at the schema layer
- [ ] Check-in **rejects** missing intent fields
- [ ] Trust computed for **every** asset including `AVAILABLE`
- [ ] Recommender returns **zero** rented / due-service / low-trust units
- [ ] Every flag has cause + action + `exposure_inr`
- [ ] ≥1 flag type derivable **only** from two sources disagreeing
- [ ] `/api/fleet/state?at=` reconstructs a past timestamp correctly
- [ ] `advance?days=N` moves overdue tiers correctly

**Frontend**
- [ ] Dealer home headline is **money**, not a count
- [ ] Every flag row: cause, action, ₹
- [ ] Healthy assets collapsed
- [ ] Empty state written
- [ ] Trust bar visible on fleet and detail
- [ ] SM sees only own site, no forecast, no other customers
- [ ] Check-in completes in under 30 seconds on a phone viewport
- [ ] Dismiss captures a reason

**Demo**
- [ ] All 13 beats run without a code change
- [ ] Reset script restores known-good state in <10s
- [ ] Screenshots of every screen saved
- [ ] Each person can explain every line they wrote

---

## 11. Guardrails

1. **Check-In = rental START, Check-Out = rental END.** Hotel convention. Backwards inverts every overdue alert.
2. **`FLAGGED` is not a state.** Six states. Flags are attributes.
3. **Never store utilisation, trust, deviation or exposure.** Derive on read — a second source of truth drifting is the exact bug this product exists to fix.
4. **Availability filter is `AVAILABLE` + not-due-service + trust ≥ threshold.** All three.
5. **`operator_id` and intent are hard-required at check-in.** Without them, two flagship features have nothing to run on.
6. **Nobody writes another person's files.** Read freely, write only your letter.
7. **API contract frozen at H0:45.** Changes go to the group chat before the code.
8. **Every threshold in `config.py`.** "Why 40%?" is answered by opening one file.
9. **Suppression matters as much as detection.** Declared standby and sub-3-day idle must produce zero flags, or the queue becomes noise and the demo dies.
10. **After H4:15, no new features.** Anything unfinished is described as forward-looking, not shown broken.
