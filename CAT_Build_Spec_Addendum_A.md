# Build Spec — Addendum A

**Apply on top of:** *CAT 5-Hour Build Spec*
**Reason:** seven items specified in the *Complete Project Document* were not carried into the build spec. One of them (Gap 1) is the core deliverable of a required outcome.

Total added work: **~55 minutes across three people.** Nothing here is optional except where marked.

---

## Gap 1 — Asset Value Ledger *(CRITICAL — required outcome 3)*

**Master doc §5.3.** Usage Logging's constraint is **"the true value the asset is bringing to the table."** The build spec computes only *idle cost*. Idle cost is the loss side. Without the earn side there is no "value," and the outcome is not satisfied.

**Owner: C · 20 min · `engine/value.py`**

```python
# engine/value.py
JOB_OUTPUT_VALUE_INR_PER_HOUR = {     # Tier C, declared
    "EXCAVATION": 4200, "LOADING": 3400, "GRADING": 3000,
    "HAULING": 2800, "STANDBY": 0,
}
FUEL_RATE_INR_PER_L = 95              # Tier C, declared

def value_ledger(eq, rental, intent, usage, today):
    """Live P&L for one asset. Every line is arithmetic a dealer can verify by hand."""
    days = (min(today, rental.check_out_at or today) - rental.check_in_at).days or 1
    revenue   = days * eq.day_rate_inr
    job       = (intent.job_type if intent else "EXCAVATION")
    productive= usage.total_engine * JOB_OUTPUT_VALUE_INR_PER_HOUR.get(job, 3000)
    idle_cost = usage.total_idle * (eq.day_rate_inr / 24)
    fuel_cost = usage.total_fuel * FUEL_RATE_INR_PER_L
    return {
        "rental_days": days,
        "revenue_earned_inr":  int(revenue),
        "productive_value_inr":int(productive),
        "idle_cost_inr":       int(idle_cost),
        "fuel_cost_inr":       int(fuel_cost),
        "net_contribution_inr":int(productive - idle_cost - fuel_cost),
        "utilisation": round(usage.total_engine /
                             max(usage.total_engine + usage.total_idle, 1e-9), 2),
    }
```

**Wire it in:**
- Add `"value": {...}` to `EquipmentView` in `schemas.py` (**do this at H0**, it's a contract change)
- Render on Equipment Detail as a small P&L block
- Roll up on Reports: fleet net contribution, and worst-5 net contributors

**Why it matters beyond compliance:** `net_contribution_inr` is the honest answer to *"is this asset earning its rental?"*, and a negative number on a machine is far more persuasive on stage than a percentage.

---

## Gap 2 — Three kinds of downtime *(required outcome 4)*

**Master doc §4.5.** The build spec has `downtime_cause()` for machine downtime only. Two of the three kinds are missing, and they have different owners — that distinction is the insight.

**Owner: C · 10 min · extend `engine/reports.py`**

```python
def downtime_breakdown(db, today):
    # 1. MACHINE downtime — on hire but not operable. Customer bears it.
    machine = count of rental-days where engine < 1
             and cause in {AWAITING_SERVICE, IDLE_UNEXPLAINED, UNASSIGNED}
             # AWAITING_PHASE and DECLARED_STANDBY excluded — not downtime

    # 2. SITE downtime — project stalled waiting on equipment. Customer bears it.
    site = Σ over fulfilled requests of
           (dispatched_at - created_at).days
           + max(0, (check_in_at - expected_arrival_by).days)   # transit overrun

    # 3. FLEET downtime — idle in the dealer's yard between rentals. DEALER bears it.
    fleet = Σ over equipment of
            (days in AVAILABLE since last CHECKED_OUT with no ALLOCATED since)

    return {"machine_days": machine, "site_days": site, "fleet_idle_days": fleet,
            "machine_by_cause": {...}}
```

**Report line to render:**
> **Downtime · 14 days** — 9 awaiting service · 3 site delay from late dispatch · 2 declared standby *(not downtime)*
> **Fleet idle · 61 days** across 12 units — ₹8,42,000 unearned

**Fleet idle is a dealer-side number nobody else will compute**, and it feeds the exposure headline directly.

---

## Gap 3 — Comparative benchmarking in reports *(required outcome 4)*

**Master doc §5.4:** *"A total is not insight."* The build spec says "3 Recharts" without specifying comparison, and specifically requires **same-type comparison only** — never a grader against an excavator.

**Owner: C · 10 min**

```python
fleet_median_by_type = usage.groupby("equipment_type").utilisation.median()

site_summary = usage.groupby("site_id").agg(
    total_rented_hours=("engine_hours","sum"),
    avg_utilisation=("utilisation","mean"),
)
# vs-median computed WITHIN type, then averaged — never cross-type
asset_vs_median = usage.assign(
    delta=lambda d: d.utilisation - d.equipment_type.map(fleet_median_by_type)
)
customer_summary = usage.groupby("customer_id").avg_utilisation.mean()
```

Three charts: **site vs site** (bar) · **asset vs its own type's median** (diverging bar, red left / green right) · **downtime by cause** (stacked bar). The customer roll-up answers *"which customers consistently under-use what they rent"* — master doc §5.4, and it's one `groupby`.

---

## Gap 4 — Flag precision metric

**Master doc §6.5.** Build spec captures dismissal reasons but never computes the metric. The metric is the whole point — it's what makes the loop visible.

**Owner: B · 5 min**

```python
# GET /api/flags/precision
acted    = flags.filter(status=="RESOLVED").count()
incorrect= flags.filter(dismissed_reason=="INCORRECT").count()
total    = flags.filter(status.in_(["RESOLVED","DISMISSED"])).count()
precision = acted / max(total, 1)
```

Render as one line on the Decision Queue footer:
> Flag precision **83%** · 5 of 6 flags led to action · 1 marked incorrect

**Say on stage:** *"Alert fatigue is the failure mode for systems like this. We measure whether our own flags deserve attention, and every dismissal makes the next batch better."* Threshold auto-tuning stays deferred — the **metric** ships.

---

## Gap 5 — "Optimize rentals" as a visible surface

**Master doc §7.4.** It's the third clause of the brief's challenge statement. Currently the four dimensions exist across separate features but are never presented as the answer to that clause — a judge scanning the brief will look for it.

**Owner: C · 5 min — a panel on Reports, no new computation**

```
Rental Optimisation
  Right machine     92%  of dispatches matched requested spec
  Right duration     3   rentals predicted to overrun · 2 running below declared need
  Utilisation       67%  fleet average (median by type: 71%)
  Idle between hires 4.2 days average · ₹8,42,000 unearned
```

Every number is already computed elsewhere. This panel just names the claim.

---

## Gap 6 — Dealer's two modes in the UI

**Master doc §3.4:** one login, two modes — record-keeping and decision-making — separated in the UI, not into two personas.

**Owner: C · 5 min — navigation grouping only**

```
DECIDE          Decision Queue · Recovery · Forecast
MANAGE          Requests · Fleet · Reports
```

Two labelled groups in the sidebar. Costs nothing, and it's a real answer to *"who uses this, an admin or a manager?"* — **"one person, and we separated the two things they do."**

---

## Gap 7 — Data tier visibility *(optional, 5 min)*

**Master doc §8.1.** The governance story is strong but currently lives only on a slide. Putting it in the product proves it isn't retrofitted.

**Owner: C — a small ⓘ on Equipment Detail**

```
Data sources
  Tier A  given schema      type, site, engine/idle hrs, rental days, operator
  Tier B  CAT-captured      location, checkpoint scans, fuel, service-meter hours
  Tier C  assumed (declared) day rate ₹18,000 · job output value · fuel ₹95/L
```

**Skip if behind schedule.** Do it if you're ahead — it pre-empts the "where did that number come from?" question rather than answering it defensively.

---

## Contract changes — apply at H0, not later

Two additions to `schemas.py`. Make them during the H0:45 freeze session or you'll be editing a frozen contract at H3.

```python
# EquipmentView — add:
"value": {"revenue_earned_inr": int, "productive_value_inr": int,
          "idle_cost_inr": int, "fuel_cost_inr": int,
          "net_contribution_inr": int, "rental_days": int}

# New endpoints:
GET /api/flags/precision   → {precision, acted, incorrect, total}
GET /api/reports/downtime  → {machine_days, site_days, fleet_idle_days,
                              machine_by_cause, fleet_idle_cost_inr}
```

Also add to `config.py`:
```python
JOB_OUTPUT_VALUE_INR_PER_HOUR = {...}
FUEL_RATE_INR_PER_L = 95
```

---

## Revised time allocation

| Person | Added | Where it fits |
|---|---|---|
| **A** | 0 min | No change. Simulator must write `fuel_liters` on every `USAGE_LOGGED` — verify it does |
| **B** | 5 min | Flag precision endpoint, during H3:15–H4:15 |
| **C** | ~50 min | Value ledger (20) + downtime breakdown (10) + benchmarking (10) + optimisation panel (5) + nav grouping (5) |

C is now the tightest. **If C is behind at H4:00, cut in this order:** Tier badges → optimisation panel → nav grouping → benchmarking charts. **Never cut the value ledger** — it is a required outcome, not a differentiator.

---

## Two demo beats to add

Insert after beat 8 (Recovery):

**8b — Equipment Detail on EQX1001, showing the value ledger**
> Revenue ₹2,70,000 · Productive ₹94,500 · Idle cost ₹1,12,500 · **Net −₹18,000**
> *"This machine is earning the dealer revenue and destroying value at the same time. Raw hours never show you that — the ratio and the ledger do."*

**11b — Decision Queue footer**
> *"Flag precision 83%. We measure whether our own alerts deserved the dealer's attention."*

Both are ~10 seconds and both land points no other team will make.

---

## Verification — everything now traced

| Master doc requirement | Where it lives |
|---|---|
| §5.1 Decision Queue, money headline, collapse, empty state | Build spec §7 Screen 1 |
| §5.2 Intent capture, mandatory operator, condition log | Build spec §7 Screen 2 |
| §5.3 **Asset Value Ledger** | **Addendum Gap 1** |
| §5.4 Comparative benchmarking, customer roll-up | **Addendum Gap 3** |
| §5.5 Tiered alerts + overrun prediction | Build spec §6.6 |
| §5.6 Forecast as pre-positioning + bias loop + MASE | Build spec §6.12 |
| §5.7 Three detection layers + cost ranking + suppression | Build spec §6.1–6.3, 6.5 |
| §4.5 **Three kinds of downtime** | **Addendum Gap 2** |
| §4.6 Overrun forms | Build spec §6.6 |
| §6.1 Idle Capital Recovery | Build spec §6.8 |
| §6.2 Trust score incl. AVAILABLE pool | Build spec §6.4 |
| §6.3 Multi-source cross-validation | Build spec §6.3 |
| §6.4 Event sourcing + time travel | Build spec §3, §5 |
| §6.5 **Flag precision** | **Addendum Gap 4** |
| §6.6 Plugin architecture | Build spec §2 `engine/plugins.py` |
| §7.2 Request validator | Build spec §6.10 |
| §7.3 Recommender w/ trust in hard filter | Build spec §6.9 |
| §7.4 **"Optimize rentals" named** | **Addendum Gap 5** |
| §7.5 `IN_TRANSIT` + arrival window | Build spec §6.3, §8 |
| §3.4 **Dealer two modes** | **Addendum Gap 6** |
| §3.5 Access matrix, audience scoping | Build spec §5, §6.3 |
| §3.6 Reciprocity — SM sees own-site value + own alerts | Build spec §7 Screen 4 + Gap 1 |
| §8.1 **Data tier visibility** | **Addendum Gap 7** *(optional)* |

Everything in the master document is now either built or explicitly deferred with a reason.
