# Build Spec — Addendum B

## Security Architecture & Stack Revision

**Supersedes:** §0 (scope substitutions) and §1 (tech stack) of the 5-Hour Build Spec.
**Applies alongside:** Addendum A.

---

## Part 1 — Security

### 1.1 The threat model, stated properly

Generic "we added login" is what every team will say. Our security requirement is **specific to this product**, and it comes straight from §3.3 of the master document:

> **Two different companies share one database.** The Dealer owns the fleet. The Site Manager is an employee of the *Customer*. A Site Manager must never, under any circumstance, see another customer's equipment, rates, operators or utilisation.

That makes this a **multi-tenant isolation** problem, not a login problem. Everything below follows from it.

| Threat | Realistic scenario | Control |
|---|---|---|
| **Broken object-level access (IDOR)** — OWASP API #1 | Site Manager at Customer A calls `/api/equipment/EQX1002`, which belongs to Customer B | Server-side tenancy scoping on **every** query (§1.3) |
| **Parameter tampering** | Client sends `?site_id=S099` for a site they don't own | Client-supplied scope is **never trusted** — derived from session only |
| **Privilege escalation** | Site Manager calls a dealer-only endpoint (`/api/forecast`, `/api/recovery`) | Role dependency at the router level (§1.4) |
| **Audit tampering** | Someone edits an event row to change what happened, in a dispute between two companies | **Database-level append-only enforcement** (§1.5) — this is the strong one |
| **Malformed input reaching state** | Check-in without `operator_id`, or with injected payload | Pydantic validation at the boundary; ORM parameterisation |
| **Credential brute force** | Repeated login attempts | bcrypt hashing + login rate limit (§1.2) |
| **Secret leakage** | DB URL or session key committed to the repo | `.env`, git-ignored; `.env.example` committed instead |

### 1.2 Authentication — signed sessions, not JWT

**Owner: C · 20 min**

JWT is unnecessary here: we have one server, no third-party consumers, and no need for stateless tokens. Starlette's `SessionMiddleware` gives us cryptographically signed, tamper-evident cookies in five lines. **That is a defensible engineering choice, not a shortcut** — say so if asked.

```python
# main.py
from starlette.middleware.sessions import SessionMiddleware
app.add_middleware(SessionMiddleware,
                   secret_key=os.environ["SESSION_SECRET"],
                   https_only=False,        # True in production
                   same_site="lax",
                   max_age=8*3600)
```

```python
# models.py
class User(Base):
    id, username, password_hash          # bcrypt via passlib
    role                                  # DEALER | SITE_MANAGER
    customer_id                           # NULL for dealer
    dealer_id                             # NULL for site manager
    site_ids                              # JSON list, site managers only
    failed_attempts, locked_until
```

```python
# routers/auth.py
from passlib.context import CryptContext
pwd = CryptContext(schemes=["bcrypt"])

@router.post("/api/auth/login")
def login(body: LoginIn, request: Request, db=Depends(get_db)):
    u = db.query(User).filter_by(username=body.username).first()
    if u and u.locked_until and u.locked_until > now():
        raise HTTPException(429, "Too many attempts. Try again shortly.")
    if not u or not pwd.verify(body.password, u.password_hash):
        if u:
            u.failed_attempts += 1
            if u.failed_attempts >= 5:
                u.locked_until = now() + timedelta(minutes=5)
            db.commit()
        raise HTTPException(401, "Invalid credentials")   # never say which field
    u.failed_attempts = 0
    request.session.update({"uid": u.id, "role": u.role,
                            "customer_id": u.customer_id,
                            "site_ids": u.site_ids})
    append_event("USER", u.id, "LOGIN_SUCCESS", {"ip": request.client.host}, u.role)
    return {"role": u.role, "name": u.username}

@router.post("/api/auth/logout")
def logout(request: Request):
    request.session.clear(); return {"ok": True}
```

**Passwords are never stored, logged, or returned.** Failed logins return an identical message regardless of whether the username exists — no account enumeration.

### 1.3 Tenancy scoping — the control that actually matters

**Owner: C (dependency) + A, B (apply it) · 15 min**

One dependency, used by **every** data endpoint. Scope comes from the session, never from the query string.

```python
# security.py
@dataclass
class Principal:
    uid: int; role: str; customer_id: int | None; site_ids: list[str]

def get_principal(request: Request) -> Principal:
    s = request.session
    if not s.get("uid"):
        raise HTTPException(401, "Not authenticated")
    return Principal(s["uid"], s["role"], s.get("customer_id"), s.get("site_ids", []))

def require_dealer(p: Principal = Depends(get_principal)):
    if p.role != "DEALER":
        raise HTTPException(403, "Dealer access required")
    return p

def scope_equipment(q, p: Principal):
    """The single chokepoint for cross-company isolation."""
    if p.role == "DEALER":
        return q                                        # own fleet only
    return q.join(Site).filter(Site.customer_id == p.customer_id,
                               Equipment.current_site_id.in_(p.site_ids))

def assert_can_view(eq, p: Principal):
    """Object-level check. Returns 404, not 403 — never confirm a resource exists."""
    if p.role == "DEALER":
        return
    if eq.current_site_id not in p.site_ids:
        raise HTTPException(404, "Not found")
```

**Contract change:** every endpoint in §5 of the build spec drops its `?role=` and `?site_id=` parameters. They were a vulnerability — a client could simply claim to be a dealer. Scope now comes from the session.

```
GET /api/equipment                 (was: ?role=&site_id=)
GET /api/dashboard                 (was: ?role=&site_id=)
GET /api/flags                     (was: ?role=&site_id=)
GET /api/reports/summary           (was: ?role=&site_id=)
```

**404 over 403 is deliberate.** Returning 403 confirms the resource exists, which leaks fleet composition to a competitor's site manager.

### 1.4 Role gating on dealer-only endpoints

**Owner: B and C · 5 min**

Per the master doc §3.5, a Site Manager never sees forecasting, recovery, the recommender, or fleet-wide exposure:

```python
@router.get("/api/forecast",        dependencies=[Depends(require_dealer)])
@router.get("/api/recovery",        dependencies=[Depends(require_dealer)])
@router.get("/api/recommendations", dependencies=[Depends(require_dealer)])
@router.get("/api/exposure",        dependencies=[Depends(require_dealer)])
```

Flags are filtered by `audience`, so a Site Manager receives only flags they can act on — never a commercial judgement about their employer.

### 1.5 Append-only enforced by the database *(the strongest control)*

**Owner: A · 10 min — this is why we're on PostgreSQL**

Application-level append-only is a convention. A convention is not a control. In Postgres we enforce it in the engine:

```sql
-- alembic revision: harden_event_log
CREATE OR REPLACE FUNCTION reject_event_mutation() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'events is append-only: % rejected on event %', TG_OP, OLD.id;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER events_no_update BEFORE UPDATE ON events
  FOR EACH ROW EXECUTE FUNCTION reject_event_mutation();
CREATE TRIGGER events_no_delete BEFORE DELETE ON events
  FOR EACH ROW EXECUTE FUNCTION reject_event_mutation();

-- defence in depth: the app role cannot mutate even if a trigger were dropped
REVOKE UPDATE, DELETE ON events FROM rental_app;
```

**Why this matters commercially, not just technically:** the event log is the evidentiary record when the Dealer and the Customer's Site Manager disagree about what happened (master doc §6.4). An audit trail that the application could silently rewrite is worthless in that dispute. This makes it tamper-evident at the storage layer.

**Demo this.** It takes 15 seconds and it is concrete:

```sql
UPDATE events SET payload = '{"tampered":true}' WHERE id = 1;
-- ERROR: events is append-only: UPDATE rejected on event 1
```

### 1.6 Actor attribution on every event

**Owner: A · 5 min**

```python
# events.py — extend
def append(db, entity_type, entity_id, event_type, payload, principal):
    db.add(Event(..., actor_role=principal.role, actor_id=principal.uid,
                 created_at=now()))
```

Every state change in the system now answers *who did this, when*. Combined with §1.5, that is a genuine audit trail rather than a log file.

### 1.7 Secrets and input hygiene

**Owner: A · 5 min**

```bash
# .env  (git-ignored; commit .env.example with placeholders)
DATABASE_URL=postgresql://rental_app:***@localhost:5432/rental
SESSION_SECRET=<openssl rand -hex 32>
```

- Pydantic validates and coerces every request body — a check-in without `operator_id` is rejected before it reaches business logic
- SQLAlchemy parameterises all queries; **no raw f-string SQL anywhere**
- CORS restricted to the frontend origin, `allow_credentials=True` (required for cookies)
- Error responses never leak stack traces or SQL

### 1.8 Security demo beat — 30 seconds, insert after beat 3

| Step | Action | Result |
|---|---|---|
| 1 | Log in as `sm_alpha` (Customer A) | Sees 8 machines across their 2 sites |
| 2 | Browser console: `fetch('/api/equipment/EQX1002')` — a Customer B asset | **404 Not Found** — not 403; we don't confirm it exists |
| 3 | `fetch('/api/forecast')` | **403 Dealer access required** |
| 4 | In psql: `UPDATE events SET payload='{}' WHERE id=1` | **ERROR: events is append-only** |

**Narration:** *"Two companies share this database. The site manager works for the customer, not the dealer — so isolation isn't a feature, it's the architecture. Scope is derived from the session and never from the request, object access is checked per-record, and the audit log is append-only at the database level, because it's the evidence when those two companies disagree."*

---

## Part 2 — Stack revisions

### 2.1 Final stack

| Layer | Technology | Justification |
|---|---|---|
| Frontend | React + Vite + TailwindCSS | Two role-scoped dashboards sharing one component library |
| Visualisation | Recharts | Utilisation trends, exposure breakdown, forecast, benchmarking |
| Backend | FastAPI (Python) | Pydantic rejects malformed input at the boundary; OpenAPI docs are the API deliverable, free |
| Database | **PostgreSQL** | `jsonb` payloads mean one event table for every event type; **and it lets us enforce append-only in the engine, not just in code** |
| Real-time | **FastAPI native WebSockets** | Broadcast on every event write; no socket.io |
| Analytics | pandas, **scikit-learn**, **statsmodels** | See §2.4 — each is genuinely used, not decorative |
| Background work | **asyncio task loop** *(not APScheduler)* | Two periodic jobs. `asyncio.create_task` + `while True: await sleep()` does it in 15 lines with zero dependencies |
| Simulation | **In-process async task** *(not a standalone service)* | Same code path, one process to run, no cross-service auth. It writes through the same repository the API uses |
| Migrations | **Alembic** | Versions the schema across three parallel developers — and carries the append-only trigger as a migration |
| Auth | **Signed session cookies (Starlette + bcrypt)** | One server, no third-party consumers — JWT's statelessness buys us nothing and costs complexity |

### 2.2 Postgres setup — 5 minutes, one command

```yaml
# docker-compose.yml
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: rental
      POSTGRES_USER: rental_app
      POSTGRES_PASSWORD: devpassword
    ports: ["5432:5432"]
```

`docker compose up -d` → `alembic upgrade head` → `python -m backend.seed`.

**If Docker fails on anyone's machine at H0, they use SQLite locally via `DATABASE_URL` and integrate on the Postgres box.** SQLAlchemy is unchanged. Don't lose 20 minutes to infra.

### 2.3 Background work + simulator — one asyncio loop, no APScheduler

**Owner: A · replaces the APScheduler section**

```python
# main.py
@app.on_event("startup")
async def start_background():
    asyncio.create_task(simulator_loop())    # every 20s = 1 simulated day
    asyncio.create_task(detector_loop())     # every 30s

async def simulator_loop():
    while True:
        try:
            with SessionLocal() as db:
                tick_usage(db); tick_locations(db); tick_scans(db)
                await broadcast({"type": "fleet_updated"})
        except Exception as e:
            log.exception(e)                  # never let the loop die
        await asyncio.sleep(20)

async def detector_loop():
    while True:
        try:
            with SessionLocal() as db:
                n = run_all_detectors(db)     # B's plugin registry
                if n: await broadcast({"type": "flags_updated"})
        except Exception as e:
            log.exception(e)
        await asyncio.sleep(30)
```

The simulator writes through the **same repository functions** the API uses — no HTTP round trip, no separate service to authenticate, one process to start.

### 2.4 WebSockets — replaces polling

**Owner: C (client) + A (server hook) · 20 min**

```python
# ws.py
class Hub:
    def __init__(self): self.active: list[WebSocket] = []
    async def connect(self, ws):
        await ws.accept(); self.active.append(ws)
    def disconnect(self, ws):
        if ws in self.active: self.active.remove(ws)
    async def broadcast(self, msg: dict):
        for ws in list(self.active):
            try: await ws.send_json(msg)
            except Exception: self.disconnect(ws)

hub = Hub()

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    if not ws.session.get("uid"):     # sessions work over WS too
        await ws.close(code=1008); return
    await hub.connect(ws)
    try:
        while True: await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)
```

**One hook, in `events.append()`** — every state change broadcasts automatically, because the system is already event-sourced. That's the architectural payoff, and it's worth saying out loud.

```jsx
// useLiveData.js
useEffect(() => {
  const ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onmessage = () => refetch();
  ws.onclose  = () => setTimeout(connect, 2000);   // reconnect
  return () => ws.close();
}, []);
```

**Fallback:** if WebSockets misbehave at H4, flip one flag to a 5-second `setInterval`. The UI is identical. Decide by H4:00 and don't debug past it.

### 2.5 Where scikit-learn and statsmodels are actually used

The stack table must be honest — every listed library needs a real call site.

```python
# scikit-learn
from sklearn.preprocessing import MinMaxScaler
# recommend.py — normalise the four scoring factors to 0..1 so weights are comparable
cols = ["freshness","historical_util","proximity","trust"]
X = MinMaxScaler().fit_transform(candidates[cols])

from sklearn.neighbors import BallTree
# recovery.py — haversine nearest-neighbour, idle assets → open requests
tree = BallTree(np.radians(request_coords), metric="haversine")
dist, idx = tree.query(np.radians(asset_coords), k=3)
dist_km = dist * 6371

from sklearn.ensemble import IsolationForest
# signatures.py — Layer 1b: catches outliers our hand-written rules don't anticipate.
# Rules give explainability; the model gives coverage. Flags from this path are
# labelled "statistical outlier" so we never present it as a diagnosis it can't make.
iso = IsolationForest(contamination=0.08, random_state=42)
outlier = iso.fit_predict(df[["engine_hours","idle_hours","utilisation","rental_days"]])
```

```python
# statsmodels
from statsmodels.tsa.seasonal import seasonal_decompose
# forecast.py — separate seasonality from trend on 18 months of synthetic history
d = seasonal_decompose(weekly_series, model="additive", period=52,
                       extrapolate_trend="freq")
raw = d.trend.iloc[-1] + d.seasonal.get(target_week, 0)
corrected = max(0, round(raw + rolling_bias))     # bias-correction loop
```

`BallTree` was previously substituted for plain numpy. **It's back** — sklearn is in the stack anyway, the call is four lines, and it's a better answer to *"does this scale?"*

---

## Part 3 — Revised timeline

Addendum B adds ~85 minutes. That is real, and it displaces something.

| Item | Owner | Min |
|---|---|---|
| Postgres + docker-compose + Alembic | A | 20 |
| Append-only trigger + actor attribution | A | 15 |
| Auth: User model, login, bcrypt, lockout | C | 20 |
| `security.py`: Principal, scoping, `require_dealer` | C | 15 |
| Apply scoping across endpoints | A, B | 10 |
| WebSocket hub + client hook | A, C | 20 |
| sklearn / statsmodels call sites | B, C | 15 |

### What this displaces — decide now, not at H4

**Deferred from Addendum A (in this order):**
1. Data tier badges (was optional)
2. Dealer two-mode nav grouping
3. "Optimize rentals" panel
4. Comparative benchmarking charts → single site-vs-site bar only

**Still non-negotiable:** Asset Value Ledger (required outcome), three-kind downtime, flag precision.

### Revised hour plan

| Window | A | B | C |
|---|---|---|---|
| **H0–H0:45** | *All three:* models (incl. `User`), schemas **without `role=`/`site_id=` params**, config, docker-compose up, Alembic baseline | | |
| **H0:45–H2** | Events + actor attribution, append-only trigger, state machine + tests, seed | Plugin registry, trust, signatures (rules) | **Auth + `security.py` first**, then App shell, components |
| **H2–H3:15** | Check-in w/ intent, check-out, simulator loop, `IN_TRANSIT` | Intent deviation, contradiction, overdue + overrun | Decision Queue, recovery, value ledger |
| **H3:15–H4:15** | Time travel, WS hub, sim injectors | IsolationForest layer, service alerts, flag precision | Recommender (+MinMaxScaler), validator, reports, forecast (+statsmodels) |
| **H4:15–H4:45** | *Freeze.* Bugs only. Seed reset. Two full run-throughs incl. the security beat | | |

**Security is built early, not bolted on at H4.** Scoping has to exist before endpoints are written, or every endpoint gets retrofitted — which is exactly how real IDOR bugs happen.

---

## Part 4 — Additions to Definition of Done

**Security**
- [ ] Unauthenticated request to any `/api/*` data endpoint → **401**
- [ ] Site Manager fetching another customer's equipment by ID → **404** (not 403)
- [ ] Site Manager calling `/api/forecast`, `/api/recovery`, `/api/recommendations`, `/api/exposure` → **403**
- [ ] No endpoint accepts `role` or `site_id` from the client
- [ ] `UPDATE` / `DELETE` on `events` rejected by the database
- [ ] Every event row carries `actor_role` and `actor_id`
- [ ] Passwords bcrypt-hashed; never logged or returned; 5 failures → 5-minute lockout
- [ ] `SESSION_SECRET` and `DATABASE_URL` in `.env`, git-ignored; `.env.example` committed
- [ ] No raw f-string SQL anywhere in the codebase

**Stack**
- [ ] Postgres running; Alembic `upgrade head` clean from empty DB
- [ ] WebSocket pushes on event write; client reconnects after a drop
- [ ] Simulator and detector loops survive an exception without dying
- [ ] sklearn and statsmodels each have a real call site we can point to

---

## Part 5 — Security one-liners

| Question | Answer |
|---|---|
| How do you handle security? | *"Two companies share this database, so isolation is the architecture, not a feature. Scope is derived from the session and never accepted from the client, object access is checked per record, and the audit log is append-only at the database level."* |
| Why not JWT? | *"One server, no third-party API consumers. JWT's statelessness buys us nothing and costs key rotation and revocation complexity. Signed session cookies are tamper-evident and revocable server-side."* |
| What's your biggest risk? | *"Broken object-level authorisation — OWASP API number one. That's why tenancy scoping is a single dependency every data endpoint uses, rather than a check each developer remembers to write."* |
| Why 404 instead of 403? | *"A 403 confirms the resource exists. That leaks another customer's fleet composition to a competitor's site manager."* |
| Why does append-only need a database trigger? | *"The event log is the evidence when the dealer and the customer disagree about what happened. An audit trail the application could silently rewrite is worthless in that dispute."* |
