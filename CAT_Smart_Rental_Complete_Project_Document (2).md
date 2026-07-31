# Smart Rental Tracking System — Complete Project Document

**CAT Hackathon**
**Status:** planning complete, ready to build
**Audience:** the three of us, and any AI agent assisting us

---

## How to use this document

This is the **single source of truth** for the project. If something is not in here, it has not been decided. If something contradicts this document, this document wins until we agree to change it together.

If you are an **AI coding agent** picking up work on this project: read §1 through §9 before writing any code. §10 tells you which module you are working on. §14 lists mistakes that will silently break the build. Do not introduce features, libraries or data fields that are not in this document — §13 explains what we rejected and why.

**Reading order for a human:** §1 (what we're building) → §5 (the seven outcomes, this is the core) → §6 (what makes us different) → §10 (your module).

| Section | Contents |
|---|---|
| 1 | The problem and our thesis |
| 2 | The provided data, and what it tells us |
| 3 | Stakeholders and users |
| 4 | Pain points and root cause — including precise definitions of **lost equipment, misallocation, downtime and rental overrun** |
| 5 | **The seven required outcomes, each with its constraint and our solution** |
| 6 | Cross-cutting innovations |
| 7 | Request → Dispatch workflow |
| 8 | Data model and governance |
| 9 | Tech stack |
| 10 | **Three-way feature split** |
| 11 | Build sequence and timeline |
| 12 | Demo script |
| 13 | Decision log — what we rejected and why |
| 14 | Gotchas that will break the build |
| 15 | Forward-looking, explicitly out of scope |
| 16 | Open items |

---

## 1. The problem and our thesis

### 1.1 The brief, as given

*Smart Rental Tracking System.* In construction and mining, companies rent machinery through registered dealers rather than owning it. Managing those rentals — tracking where equipment is, who is using it, when it is due back, and predicting upcoming demand — is still largely manual or spreadsheet-based.

This results in:
- Equipment being lost or unaccounted for
- Delays and downtime due to misallocation
- Unexpected rental extension and costs

**Challenge:** design a smart asset rental tracking system that can track and monitor rented equipment in real time, predict demand, flag under-utilised assets, optimise rentals, and log usage and conditions.

**Seven expected outcomes** (the brief groups these as six headers, but Usage Logging and Summary Reporting are two distinct deliverables, so we track seven):
1. Asset Dashboard — list of all rented equipment with live status *(data may be assumed real-time)*
2. Check-in / Check-out system — QR code / RFID simulation / user entry
3. Usage Logging — runtime hours, fuel usage, location, idle hours
4. Summary of total rented hours, usage per site, downtime
5. Overdue alerts and notification — remind users when return time approaches
6. Demand Forecasting — pre-position equipment by predicting what will be needed where and when
7. Anomaly Detection — use historical data to detect misuse, e.g. long idle hours, unassigned equipment

**Additional instructions given verbally / in session notes:**
- If extra data is needed, **justify it**
- Build the application first, then extend via **plugins**
- **Justify the tech stack** — only use tools that are actually used and understood
- Deliverable format: API, application, PPT — our choice

### 1.2 Our thesis

Equipment tracking today happens on spreadsheets updated whenever someone remembers. A spreadsheet row is a **snapshot**: correct at the moment it is written, and increasingly wrong afterwards — with no way of knowing *how* wrong.

That creates a **gap between an asset's real state and its recorded state**. The gap is not fixed. It grows the longer nobody checks. Every decision made from the record is only as good as how small that gap was at the moment of deciding.

**All three symptoms in the brief are the same gap, surfacing at different points in the lifecycle:**

| Symptom | What actually happened |
|---|---|
| Equipment lost or unaccounted for | The gap grew until location data was simply absent or wrong |
| Delays and downtime from misallocation | An allocation was decided against a record that had already drifted |
| Unexpected rental extension and costs | Nobody caught, **in time**, that a return date had passed |

**Therefore our job is not "track equipment." It is to shrink the gap, and to act on the record fast enough that the gap never has time to cost anything.**

### 1.3 The pitch line

> Every other team will build a system that reports what happened. We build one that **prices what it is costing**, and tells the dealer **which machine to move to recover it**.

### 1.4 First principles this rests on

These hold regardless of CAT, industry or scale. Every design decision in this document traces to one of them.

1. **A physical asset can only be in one place at one time — but knowing that requires an active recording event.** Without one, location is unknown by default, not known.
2. **Information decays without continuous capture.** The moment someone stops updating the record, the gap starts growing.
3. **Value is generated only when an asset is doing work.** Every hour it isn't, capital depreciates at zero return — whether or not anyone is looking.
4. **Time is one-directional.** Once a rental deadline passes, cost accrues automatically. There is no undo, and detection after the fact has zero decision value.
5. **No single party has complete information by default.** Dealer knows contract terms, operator knows real usage, site manager knows on-ground reality. Nothing forces these to reconcile.
6. **A decision is only as good as the information available at the moment it must be made.** Data arriving after the decision point is worthless even if perfectly accurate.

---

## 2. The provided data, and what it tells us

### 2.1 The sample table

| Equipment ID | Type | Site ID | Check-In | Check-Out | Engine Hrs/Day | Idle Hrs/Day | Rental Days | Last Operator ID |
|---|---|---|---|---|---|---|---|---|
| EQX1001 | Excavator | S003 | 2025-04-01 | 2025-04-16 | 1.5 | 10 | 15 | OP101 |
| EQX1002 | Crane | **NULL** | 2025-03-10 | 2025-03-30 | 0 | 11 | 20 | **NULL** |
| EQX1003 | Bulldozer | S002 | 2025-02-15 | 2025-03-11 | 7.5 | 0.5 | 25 | OP203 |
| EQX1004 | Excavator | S004 | 2025-05-05 | 2025-05-15 | 2 | 9 | 10 | OP106 |
| EQX1005 | Bulldozer | S006 | 2025-01-01 | 2025-01-31 | 8 | 0 | 30 | OP301 |
| EQX1006 | Grader | S001 | 2025-04-05 | 2025-04-23 | 3 | 6 | 18 | OP114 |
| EQX1007 | Excavator | **NULL** | 2025-03-20 | 2025-04-01 | 0 | 12 | 12 | **NULL** |

### 2.2 What the data tells us — this is the specification

**Finding 1 — Check-In means rental START, Check-Out means rental END.**
Verified by arithmetic across every row. EQX1005: 2025-01-01 → 2025-01-31 = 30 days = Rental Days. EQX1004: 05-05 → 05-15 = 10 = Rental Days. This is the **hotel convention**, not the library convention.

> **This is the single most dangerous thing in the project.** Code it the intuitive way round and every rental-day calculation and every overdue alert inverts.

**Finding 2 — Utilisation ratio is the real signal, not raw engine hours.**

Utilisation = engine ÷ (engine + idle)

| Equipment | Engine | Idle | Ratio | Read |
|---|---|---|---|---|
| EQX1005 | 8 | 0 | **100%** | Best in fleet |
| EQX1003 | 7.5 | 0.5 | 94% | Healthy |
| EQX1006 | 3 | 6 | 33% | Weak |
| EQX1004 | 2 | 9 | 18% | Underused |
| EQX1001 | 1.5 | 10 | 13% | Severely underused |
| EQX1002 | 0 | 11 | **0%** | Never ran |
| EQX1007 | 0 | 12 | **0%** | Never ran |

> **Correction to an earlier team assumption:** EQX1005 is **not** underused. 8 engine hours with 0 idle is a full working shift at 100% utilisation — the best-performing asset in the table. Raw hours mislead; the ratio does not.

**Finding 3 — "Unaccounted asset" is one clean anomaly class, not three signals.**
NULL Site ID, NULL Operator ID, and 0 engine hours **co-occur perfectly**: EQX1002 and EQX1007 have all three. No other row has any of them.

> **Correction:** EQX1006 does **not** have a NULL operator. It is Grader / S001 / OP114. An earlier note had this wrong.

**Finding 4 — The three nullable columns are the three anomaly conditions.**
The session notes describe check-in as capturing *"which machine, who?, project site."* Those are exactly Equipment ID, Last Operator ID, Site ID — the three fields that can be NULL. **The questions the brief asks at check-in are the anomaly conditions.** This is why operator assignment must be mandatory.

**Finding 5 — The data has no transit column.**
There is no state between "at dealer" and "at site." Yet the loss scenario in the brief lives entirely in that gap. We add it (§5.2, §7).

---

## 3. Stakeholders and users

### 3.1 The commercial chain — confirmed with a CAT associate

```
CAT (manufacturer)
  └── Dealer  (rents / sells / services CAT equipment)
        └── Customer  (rents equipment for their projects)
              └── Site Manager  (the customer's own employee, runs one or more sites)
                    └── Operator  (physically runs the machine)
```

### 3.2 Who logs in — two roles only

| Party | Logs in? | Reasoning |
|---|---|---|
| **CAT** | No | Indirect beneficiary. Dealers who run efficiently keep customers happy and buy more equipment. No operational reason to log in |
| **Dealer** | **Yes — PRIMARY user** | Owns the fleet. Needs fleet-wide visibility, allocation decisions, forecasting, anomaly response. This is who the brief means by "companies" |
| **Customer** | No | Benefits indirectly — fewer delays, fairer costs. Represented in the system by their Site Manager |
| **Site Manager** | **Yes — SECONDARY user** | Physically closest to the machine. The natural point for check-in/out and condition logging. Scoped to their own site(s) only |
| **Operator** | No | An **entity in the data**, not a login. `Last Operator ID` is populated by the Site Manager at check-in. Without that step, the "unassigned equipment" anomaly can never be resolved by anyone |

### 3.3 The structural fact that drives the entire design

> **The Site Manager works for the Customer, not the Dealer.**

Our primary user depends on an employee of a **different company** to enter accurate data, with no employment incentive to be thorough. This one fact drives three decisions that no other team will make:

1. **Manual entry alone can never be trusted** → automated sources must cross-check it (§6.3)
2. **The Site Manager must receive genuine value or check-in compliance decays** → reciprocity is built into the access matrix (§3.5)
3. **Cross-company disagreement needs an evidentiary record** → event sourcing (§6.4)

### 3.4 Dealer = one login, two modes

Do **not** build separate "admin" and "fleet manager" personas. In a small dealer branch it is one person. Instead separate the two *functions* inside the UI:

- **Record-keeping mode** — low friction, fast data entry
- **Decision mode** — deliberate review, alerts, allocation

If a mentor later says these are different people at scale, only the permissions layer changes, not the architecture.

### 3.5 Access matrix

> **Governing principle:** the Site Manager sees their own operational reality. The Dealer sees the fleet. **Neither ever sees another customer's data.**

| Data / feature | Dealer | Site Manager | Reasoning |
|---|---|---|---|
| Asset dashboard | Full fleet, all sites | **Own site(s) only** | Their operational reality |
| Live status + trust score | Full | Own sites | |
| Check-in / Check-out | View all | **Performs it** | Physically closest to the machine |
| Usage logging | View all | Enter / confirm own site | |
| Own-site efficiency data | Yes | **Yes** | They can act on it. Withholding makes the tool useless to them |
| Other customers' equipment | Yes | **Never** | Commercial confidentiality. Non-negotiable |
| Fleet benchmarks | Yes | **Anonymised only** | "Your excavator use is below typical" is useful; naming another customer is a breach |
| Overdue alerts | Fleet-wide | Own site only | |
| Anomaly flags | Full fleet | **Own site, actionable only** | See asymmetry (b) |
| Demand forecast | Yes | **No** | Dealer inventory planning; reveals commercial position |
| Operator-level data | **Yes** (mentor-confirmed) | Own operators | Confirmed acceptable |
| Rental rates / billing | Full | Own contracts only | |
| Recommendation engine | **Yes** | **No** | See asymmetry (a) |

**Two deliberate asymmetries — both defensible under questioning:**

**(a) The Site Manager does not get the recommendation engine.** A dealer-built recommender inside the customer's dashboard is a sales tool wearing an advisor's badge. The moment the Site Manager suspects that, they distrust every screen in the app. They get a **request form** instead — *what I need, where, when, how long*. They state need; the Dealer proposes supply. That matches the real commercial relationship.

**(b) The Site Manager sees flags they can fix, not judgements about their employer.** Visible to them: unassigned operator, unconfirmed arrival, return date approaching. Not visible: *"this site over-rented by 4 units."* That is a commercial conversation between Dealer and Customer, not an accusation delivered through a dashboard to a junior employee.

### 3.6 The reciprocity problem — say this out loud in the pitch

The Site Manager **creates nearly all the data and would ordinarily consume none of it.** That asymmetry is precisely how systems like this die in real deployment: check-in becomes optional, then rare, then skipped — and the machine silently becomes EQX1007.

Our answer: they get own-site efficiency insight, anonymised benchmarks, condition-log evidence that protects them in return disputes, and their own return alerts. **Adoption is an engineering requirement, not an afterthought.** No other team will make this argument.

---

## 4. Pain points and root cause

### 4.1 Root cause

Restating §1.2: the gap between real state and recorded state, which grows unchecked and is never measured.

### 4.2 Full pain point register

| # | Pain point | Who feels it | Derived from | Our mechanism |
|---|---|---|---|---|
| 1 | Location unknowable without an active recording event | Dealer, Site Manager | Principle 1 | Multi-source capture (§6.3) + trust score (§6.2) |
| 2 | Information decays silently after entry; every decision uses stale data | Dealer, ops staff | Principle 2 | **Trust score decays visibly** — staleness becomes a visible risk |
| 3 | Idle equipment bleeds capital continuously, unnoticed until audit | Dealer, finance | Principle 3 | Value ledger (§5.3) + Idle Capital Recovery (§6.1) |
| 4 | Overrun cost accrues automatically with no natural trigger to stop it | Customer, Dealer | Principle 4 | Tiered pre-emptive alerts + overrun prediction (§5.5) |
| 5 | No single party holds complete information; disputes are structural | All | Principle 5 | Event log as shared evidentiary record (§6.4) |
| 6 | Data arriving after the decision point has zero value | Dealer | Principle 6 | Live push; flags surfaced at allocation time, not in a monthly report |
| 7 | Transit is an unowned blind spot | Dealer, Site Manager | Brief's loss scenario | `IN_TRANSIT` state + arrival window (§7) |
| 8 | Requests are unvalidated human estimates | Dealer, Site Manager | CAT session context | Request deviation check (§7.2) |
| 9 | No accountability record when two companies disagree | Dealer, Customer | Principle 5 | Event sourcing |
| 10 | Manual spreadsheet effort itself | Dealer admin staff | Brief | Automated capture + derived state |
| 11 | No visibility into condition/usage for maintenance planning | Service teams | Brief ("log usage **and conditions**") | Condition log at check-in/out + service alerts |
| 12 | Reactive rather than proactive positioning | Dealer planning | Brief | Forecast as pre-positioning instruction (§5.6) |
| 13 | Downtime is unmeasured and unattributed — three different kinds treated as one | Customer, Dealer, Service | Brief (named twice) | Three-kind decomposition with cause attribution (§4.5) |
| 14 | Rentals not optimised — wrong machine, wrong duration, idle between hires | Dealer, Customer | Brief ("optimize rentals") | Four-dimension optimisation, all surfaced with rupee value (§7.4) |
| 15 | Misuse detectable only from history, not from a current snapshot | Dealer | Brief ("use the **historical** data") | All three detection layers read event history, not current state (§5.7) |

**Every explicit statement in the brief is now traced to a mechanism.** The three named symptoms are each decomposed in §4.3–§4.6; the three challenge clauses (track, predict/flag, optimise) are covered in §5, §5.6–§5.7 and §7.4; the seven expected outcomes are each given their own constraint and solution in §5.

### 4.3 "Lost or unaccounted for" — defined precisely

**It almost never means stolen.** It means *administratively* lost: the machine exists, possibly being used productively right now, but no record can say where it is, who has it, or whether it is still earning. To the dealer that is functionally identical to it being gone — they cannot rent it, service it, bill for it, or plan around it.

EQX1002 and EQX1007 are both examples in the given data: a rental period recorded, but NULL site, NULL operator, zero engine hours. Someone rented those machines. Nobody knows where they went.

**Framing for the pitch:** *"Lost equipment isn't really lost. It was never recorded in the first place."*

Six forms, and each needs a different mechanism:

| Form | What happened | Frequency | Our mechanism |
|---|---|---|---|
| **Never recorded on arrival** | Reached site, nobody logged it | Most common | Mandatory check-in (§5.2) + "arrived but unaccounted" contradiction (§5.7 L3) |
| **Moved without notice** | Customer shifted it between their own sites mid-rental — legitimate, dealer never told | Very common | Location changed with no check-out logged (§5.7 L3) |
| **Transfer fell through the gap** | Left A, expected at B, confirmed at neither | The brief's stated scenario | `IN_TRANSIT` + arrival window (§7.5) |
| **Off-hire not recorded** | Customer stopped using it, record still says on-hire — or the reverse | Common; causes billing disputes | "Return recorded, still running" + zero-usage-against-intent flag |
| **Ghost inventory** | Dealer's system says available; physically it isn't at the yard | Found at audit | **Trust decay applied to the `AVAILABLE` pool** (§7.3) |
| **Genuinely not returned** | Rare, highest single cost | Rare | Overdue escalation (§5.5) |

**Four separate costs, only one of which is the machine:** opportunity cost (cannot be re-rented while depreciating), service lapse (cannot maintain what you cannot find — damages the asset, can void warranty), billing ambiguity (over- or under-billing both damage the customer relationship), and audit/insurance risk (physical inventory does not reconcile to the books).

**Why it happens structurally:** location is knowable only through an active recording event (Principle 1). There is no default state of "known." The machine's position was never captured — and the person best placed to capture it is the Site Manager, who works for the Customer (§3.3).

**What this reframes:** the feature is not "find missing machines." It is **"make sure a machine is never unrecorded long enough to become missing."** Trust score decay is the mechanism that matters most here — everyone else will detect a machine that is *definitely* missing; ours flags the machine that is **quietly becoming** missing, while there is still time to make a phone call.

### 4.4 Misallocation — defined precisely

**We commit to the neutral reading.** Misallocation is **not** a dealer deliberately under-serving customers to extend rentals. The brief never says that, it is unfalsifiable, it is insulting to the people judging us, and no tracking system could fix it anyway.

**Misallocation is an information failure:** the wrong equipment ends up in the wrong place because the person deciding did not have current information at the moment they decided.

Four distinct forms, all visible in the provided data:

| Form | What it looks like | Evidence | Our fix |
|---|---|---|---|
| **Wrong spec** | 16t requested when 20t was needed | CAT session context | Structured request capture + historical deviation check (§7.2) |
| **Wrong unit** | A due-for-service or poorly-matched unit sent when a better one was free | — | Availability + service status as **hard pre-filter**, then rank (§7.3) |
| **Stranded capacity** | Machine idle at Site A while Site B waits | EQX1001 — 13% over 15 days | **Idle Capital Recovery Engine** (§6.1) |
| **Unallocated entirely** | Assigned to no site, no operator, never ran | EQX1002, EQX1007 | Hard anomaly flag + mandatory operator at check-in |

**Pitch line:** *"Misallocation isn't a judgement failure, it's an information failure. We don't make the allocation decision — we make sure it's made against something true, and we show how true it is."*

### 4.5 Downtime — defined precisely

The brief names downtime **twice**: in the pain point (*"delays and downtime due to misallocation"*) and again in expected outcome 4 (*"summary of total rented hours, usage per site, downtime"*). Treating it as one number on a report is the thin answer, and *"how do you measure downtime?"* is an obvious judge question.

**There are three distinct kinds, with different owners and different costs.** Conflating them produces a metric nobody can act on.

| Kind | Definition | Who bears the cost | How we detect it |
|---|---|---|---|
| **Machine downtime** | Asset on hire but not operable — breakdown, awaiting service, awaiting parts | **Customer** (paying for an unusable machine) and Dealer (reputational) | Engine hours drop to ~0 against declared intent, with operator and site still assigned, sustained. Signature row 3 in §5.7 |
| **Site downtime** | Project stalled because the required equipment is absent, late, or wrong spec | **Customer** — this is the "delays" half of the pain point | Open request age; transit-window breach; request-deviation flag raised pre-dispatch (§7.2) |
| **Fleet downtime** | Asset idle in the dealer's yard between rentals, or on hire but unused | **Dealer** — pure capital burn, Principle 3 | Days in `AVAILABLE` with no allocation; intent-deviation on hired units (§5.7 L2) |

**How each is measured:**

| Metric | Formula |
|---|---|
| Machine downtime days | Days on hire where `engine_hrs ≈ 0` **and** cause ≠ declared standby |
| Site downtime days | `dispatch_confirmed_at − request_raised_at`, plus transit overrun |
| Fleet idle days | Days in `AVAILABLE` between `CHECKED_OUT` and next `ALLOCATED` |
| **Downtime attributed by cause** | Every downtime day is tagged: service / awaiting phase / unassigned / breakdown / awaiting equipment |

**Why attribution matters more than the total.** *"14 downtime days last month"* is a number. *"9 were awaiting parts, 3 were site delays from late dispatch, 2 were declared standby and are not downtime at all"* is three different corrective actions belonging to three different people. Declared intent (§5.2) is what makes this attribution possible — without it, standby equipment is indistinguishable from a breakdown.

**This is what §5.4 reports on, and it satisfies outcome 4's third clause explicitly.**

### 4.6 "Unexpected rental extension and costs" — defined precisely

The third symptom in the brief, and the one with the sharpest financial edge. Like the other two, it has distinct forms rather than being a single failure.

| Form | What happened | Who bears it | Our mechanism |
|---|---|---|---|
| **Silent overrun** | Return date passed, nobody noticed, charges accrued automatically | Customer (unbudgeted cost), Dealer (fleet unavailable for the next customer) | Tiered alerts at T-7 / T-2 / T-0 (§5.5) |
| **Predictable overrun** | The job was always going to take longer than contracted; nobody projected it | Both — an avoidable dispute | **Overrun prediction** from usage trajectory vs. declared intent (§5.5) |
| **Wrong-machine overrun** | Under-specified equipment made the job take longer, extending the rental | Customer pays for the dealer's allocation error | Request deviation check pre-dispatch (§7.2) |
| **Breakdown-forced extension** | Machine down mid-rental; time lost, rental extended to compensate | Contested — who pays for the lost days? | Machine-downtime attribution (§4.5) provides the evidence |
| **Disputed billing** | Off-hire never recorded; the record says on-hire, the customer says returned | Relationship damage on both sides | Event log as evidentiary record (§6.4) + condition log at check-out (§5.2) |

**Why this is irreversible and therefore urgent (Principle 4):** overrun cost accrues automatically once a date passes. There is no natural trigger to stop it and no undo. Detection after the fact has zero decision value — the money is already spent. **This is the entire justification for the word *"well before"* in the overdue-alerts constraint** (§5.5).

**The dealer-side cost nobody counts:** an overrun machine is fleet that cannot serve the *next* customer. The visible cost is a billing line. The invisible cost is a rental that never happened — which the exposure figure on the dashboard (§5.1) captures and a spreadsheet never would.

### 4.7 Scope note — "machinery and tools"

The brief says *"companies often rent machinery **and tools**."* We model **heavy machinery** — excavators, cranes, bulldozers, graders — which is what the entire provided dataset contains.

**Stated deliberately rather than silently ignored:** smaller tools are higher-count, lower-value, and typically carry no telemetry, so per-asset tracking economics differ. Our data model does not prevent them — tools are simply `Equipment` rows with no telemetry source, which degrades them to manual-check-in-only. Their trust score would therefore decay faster, which is the correct behaviour: a tool nobody has scanned in two weeks genuinely is less certain than a machine reporting engine hours. **Bulk/kit-level check-in for tools is named as forward-looking (§15) rather than built.**

---

## 5. The seven outcomes — each with its own constraint

**This section is the core of the solution.** The session notes attach a **specific constraint to each outcome**. That constraint is the test each feature must pass. We designed each feature to satisfy *its own* constraint rather than treating the seven as a uniform checklist.

| Outcome | Its constraint (verbatim from notes) |
|---|---|
| Asset dashboard | *"drives decisions — dashboard should answer what decision to make"* |
| Check-in / Check-out | *"which machine, who?, project site"* → **"do not underutilise the product"** |
| Usage logging | → **"true value asset is bringing to table"** |
| Overdue alerts | *"automatically notifies **well before** rental dues, how it alerts managers"* |
| Demand forecasting | → **"reduce wait time and down time"** |
| Anomaly detection | *"look at table, machines with no operator, more idle times"* → **"solution automatically detects underutilised, misuse"** |
| Summary reporting | *"summary of total rented hours, usage per site, downtime"* |

---

### 5.1 Asset Dashboard

**Constraint:** must answer *what decision to make*, not display status.

**Our design — the Decision Queue.** The dashboard is not a table of machines. It is a **ranked list of pending decisions.**

- **Headline is a single figure:** *capital currently exposed across the fleet* — not a machine count
- **Rows sorted by needs-attention**, never by Equipment ID. Healthy assets collapse out of the way
- **Each row carries four things:** what's wrong, why (diagnosis), what to do, what it's costing
- **Empty state matters:** if nothing needs a decision, say so plainly. A dashboard honest about "all clear" is one you trust when it *does* raise something

**The test, applied to every element on the screen:** *would a manager change an action because of this?*

| ✗ Fails | ✓ Passes |
|---|---|
| "47 machines rented" | "6 machines need a decision today · ₹3.4L exposed" |
| Sorted by Equipment ID | Sorted by cost impact, flagged first |
| Badge: "Underutilised" | "81% below declared need · 15 days · S002 has an open request" |
| All anomalies shown equally | Ranked by rupee exposure |

**Deliberate limit — we surface, we do not decide.** The Dealer has context we don't: a machine idling at 13% may be standby equipment the customer pays to keep on site. We show the deviation, attach the evidence, propose an action, and let the human commit. Three reasons this holds up under questioning:

1. A confident wrong recommendation costs more trust than no recommendation
2. Accountability sits with the human — a dealer won't adopt a tool that makes decisions it can't be held responsible for
3. Trust is asymmetric — a wrong suggestion costs a little credibility; a wrong instruction costs the user

**Alert fatigue is the failure mode.** If six things are flagged daily and four are noise, the dealer stops looking and we have rebuilt the spreadsheet with worse ergonomics. Every threshold is set against *"would a dealer actually act on this?"* — not *"is this technically anomalous?"*

**Site Manager version:** same Decision Queue pattern, scoped to their sites, showing only flags they can act on (§3.5b).

---

### 5.2 Check-In / Check-Out

**Constraint:** *which machine, who, project site* → **"do not underutilise the product."**

We read that constraint as an instruction: **check-in must actively prevent underutilisation, not merely record arrival.** That reading produced our most original feature.

#### Intent Capture — the innovation

At check-in the Site Manager declares, in three taps:

| Field | Options / input |
|---|---|
| **Job type** | Excavation / Loading / Grading / Hauling / **Standby** |
| **Expected engine hours per day** | Numeric |
| **Expected duration** | Days |

That declaration becomes the machine's **baseline**. From that moment, underutilisation is not a guessed threshold — it is **measured deviation from what the customer themselves said they needed.**

| Without intent capture | With intent capture |
|---|---|
| "EQX1001 is at 13% — is that bad?" | "Declared 8 hrs/day. Running 1.5. **81% below declared need.**" |
| Threshold is arbitrary and argued with | Threshold is the customer's own number, undeniable |
| Standby equipment falsely flagged | Standby declared upfront → correctly suppressed |

**Three problems solved at once:**

1. **The arbitrary-threshold problem disappears.** We never have to defend *"why 20%?"* to a judge. We cite the customer's declaration.
2. **False positives collapse.** Declared standby is not flagged. This is our concrete answer to alert fatigue.
3. **The customer conversation changes.** Not *"you're wasting our machine"* but *"you asked for 8 hours a day, you're using 1.5 — do you still need this unit, or should we reallocate it and stop your billing?"* That is a dealer **retaining** a customer, not policing one.

#### Everything else captured at check-in

| Field | Why |
|---|---|
| Equipment ID | *which machine* |
| **Operator ID — MANDATORY** | *who.* Without this the "unassigned equipment" anomaly named in the brief is permanently undetectable |
| Site ID | *project site* |
| Condition notes + photo | Brief says log usage **and conditions**. Doubles as dispute evidence protecting the Site Manager (§3.6) |
| Timestamp | Rental clock starts |

**At check-out:** condition notes + photo again (before/after comparison), final usage reconciliation, rental days finalised, machine returns to `AVAILABLE`.

**Mechanism:** QR scan, RFID checkpoint, or manual entry — whichever fires first. All three write the same event type. The brief explicitly permits *"QR code / RFID simulation / user entry."*

**This is the highest-leverage screen in the product.** Everything downstream — every dashboard status, every flag, every alert — is only as good as whether check-in happened. It must be the **lowest-friction thing we build**: under 30 seconds, works on a phone, three taps for intent.

> ⚠ **Check-In = rental START. Check-Out = rental END.** See §2.2 Finding 1.

---

### 5.3 Usage Logging

**Constraint:** the output must be **"the true value the asset is bringing to the table."**

Raw hours are not value. A logging feature that ends in a table of numbers **fails this constraint.**

#### The Asset Value Ledger

Every asset carries a live P&L:

| Line | Computation |
|---|---|
| Revenue earned | rental days elapsed × day rate |
| Productive value | engine hours × job-type output value |
| **Cost of idle** | idle hours × hourly-equivalent rate |
| Fuel cost | litres consumed × rate |
| **Net value contribution** | the number the dealer actually acts on |

**What we log** (raw): runtime hours, fuel usage, location, idle hours, per day, per asset.
**What we surface** (derived): utilisation ratio, value contribution, deviation from declared intent.

**Why the ratio and not the raw number:** 8 engine hours on EQX1005 (0 idle) is excellent. 8 engine hours on a unit idling 12 is not. See §2.2 Finding 2.

This ledger is the **input** to the Idle Capital Recovery Engine (§6.1) and to cost-ranking every flag (§5.7).

---

### 5.4 Summary Reporting

**Constraint:** total rented hours, usage per site, downtime — an aggregate view distinct from the live dashboard.

**Our design — comparative, not merely aggregate.** A total is not insight. Every figure is benchmarked:

- Site vs. site utilisation, ranked
- Asset vs. fleet median **for its type** (a grader shouldn't be compared to an excavator)
- Downtime attributed **by cause**: service / awaiting phase / unassigned / breakdown
- Customer-level: which customers consistently under-use what they rent

**Why this is a separate screen from the dashboard:** the dashboard answers *act now*. This answers *plan next quarter*. Different time horizon, different user posture, different screen.

**Scoping:** Dealer sees fleet and per-customer. Site Manager sees own sites plus **anonymised** fleet benchmarks — enough to know they are below typical, never enough to identify another customer.

---

### 5.5 Overdue Alerts

**Constraint:** two parts — *"automatically notifies **well before** rental dues"* and *"**how** it alerts managers."*

The load-bearing words are **well before**. An alert **on** the due date is a notification. An alert **ahead** of it is a decision window. That distinction is the entire feature — cost accrues automatically and irreversibly (Principle 4), so detection after the fact has zero decision value.

The second clause asks specifically about **mechanism**, so escalation is designed, not incidental.

#### Tiered escalation

| Trigger | Recipients | Posture |
|---|---|---|
| **T-7 days** | Site Manager | Advisory — "returning on schedule?" |
| **T-2 days** | Site Manager **+ Dealer** | Action required — extend, return, or reallocate |
| **T-0** | Both | Rental window closes today |
| **Overdue** | Dealer escalated + Customer contact flagged | Billing implication stated explicitly |
| **Predicted overrun** *(any time)* | Dealer | "At current usage, this job needs ~4 more days than contracted" |

#### Overrun prediction — the innovation on this outcome

Usage trajectory **versus declared intent** (§5.2) **versus contracted duration** tells us a rental will overrun **before the deadline exists as a problem**. The dealer can pre-negotiate an extension rather than chase a dispute.

Example: declared 14 days at 8 hrs/day = 112 expected engine hours. Actual pace 6 hrs/day → 18.7 days needed. Flag at day 4, not day 14.

#### Alert mechanics
- In-app alert centre, grouped by tier
- Recipient list widens with each tier
- **One-tap actions:** extend / recall / reallocate / dismiss-with-reason
- Dismissal reason feeds threshold tuning (§6.5)

---

### 5.6 Demand Forecasting

**Constraint:** **"reduce wait time and down time."**

**This reframes the whole feature.** The success metric is **not forecast accuracy.** A statistically excellent forecast that nobody acts on scores **zero** against this constraint.

#### Forecast as a pre-positioning instruction

Output format is fixed and non-negotiable:

> **Site S003 · Excavator · week of 12 Aug · confidence: medium**
> 2 units likely required.
> 1 currently within 40 km at 13% utilisation.
> **Pre-positioning saves an estimated 3 days of wait time.**

Naming a **site, a type, and a window** makes it actionable. Attaching **estimated wait time saved** makes it measurable against the stated constraint.

**Design test:** a forecast the dealer cannot act on is a chart, not a feature.

#### The honesty position — state this out loud in the pitch

We have seven rows and no time series. Training a deep model on that is theatre, and a CAT engineer will identify it in about four seconds. So we build:

- A **transparent baseline**: rental frequency by site and equipment type, plus seasonality, over generated history
- A **stated data threshold** for the ML upgrade: roughly 12 months of daily records across 50+ assets
- **Interfaces designed so a trained model drops in behind them** without a rewrite

> Knowing when **not** to reach for ML reads as senior. Reaching for it and having it collapse under one question reads as the opposite.

---

### 5.7 Anomaly Detection

**Constraint:** *"look at table, machines with no operator, more idle times"* → **"solution automatically detects underutilised, misuse."** The word doing the work is **automatically** — the dealer must not have to hunt.

*"Look at table"* is the most useful instruction in the notes: **the sample data contains its own answer key.** Our rules are derived from the data we were handed, not invented.

**On the brief's phrase *"use the historical data to detect misuse"* — state this explicitly, because it is a direct instruction.** All three layers read history, not just current state, and this is a design choice rather than an accident:

| Layer | What history it reads |
|---|---|
| Signature classification | **Duration** is a discriminating field. Zero engine hours for two days is a phase gap; for two weeks it is a breakdown or an over-order. The same instantaneous reading means opposite things depending on how long it has persisted |
| Intent deviation | Cumulative actual usage across the whole rental against the declared baseline — a single low day proves nothing, a trend does |
| Cross-source contradiction | Requires the **event sequence**, not the current row. *"Location changed with no check-out logged"* is only visible by replaying ordered events |
| Threshold tuning | Dismissal history per equipment type and per site (§6.5) |

This is a further argument for event sourcing (§6.4): a current-values table cannot answer *"how long has this been true?"*, and every meaningful anomaly in this domain depends on that question.

#### Layer 1 — Signature classification

Field combinations map to specific diagnoses. Same numbers, different stories, different responses:

| Engine | Idle | Operator | Site | Duration | Diagnosis | Action |
|---|---|---|---|---|---|---|
| 0 | 0 | NULL | NULL | any | **Unaccounted asset** | Locate immediately |
| 0 | high | assigned | assigned | short | Awaiting project phase | **Suppress — normal** |
| 0 | high | assigned | assigned | long | Breakdown or over-ordered | Service check |
| low | high | assigned | assigned | long | Genuine under-utilisation | Recall / reallocate |
| high | 0 | NULL | assigned | any | Untracked operator | Data fix |

Two clean classes fall straight out of the sample data: **unaccounted** (EQX1002, EQX1007) and **low-utilisation** (EQX1001, EQX1004, EQX1006).

**Fairness note:** signature classification means we never flag an operator for negligence when the machine was simply waiting on a project phase to start. This matters — flagging without cause damages a real person at a customer company.

#### Layer 2 — Intent deviation

Actual usage vs. declared intent from check-in (§5.2). Turns *"13% seems low"* into *"81% below what you declared you needed"* — no arbitrary threshold to defend.

#### Layer 3 — Cross-source contradiction

Independent sources disagreeing is itself a finding:

| Finding | Derived from | Severity |
|---|---|---|
| **Possible loss in transit** | Location changed, no check-out logged | Critical |
| Arrived but unaccounted | Automated arrival confirmed, no human check-in within N hours | High |
| Return recorded, still running | Checked out, engine hours still accruing | High |
| Working untracked | High engine hours, operator NULL | Medium |
| Claimed present, unconfirmed | Manual check-in, no automated source agrees | Medium |

**Every one of these is derivable from no single source alone.** This is the answer when a judge asks what we actually engineered.

#### Cost ranking

Every flag carries `idle_days × day_rate = capital burned`. Three effects:
- The queue **self-sorts** — attention goes to the biggest loss first
- The headline becomes *"₹3.4L exposed"* instead of *"6 anomalies"*
- The dashboard genuinely **drives decisions** (§5.1's constraint) rather than reporting status

| ✗ | ✓ |
|---|---|
| "6 anomalies detected" | "1 to locate, 1 to service, 2 to reallocate, 2 no action — **₹3.4L exposed**" |
| A report | A work queue |

---

## 6. Cross-cutting innovations

These serve multiple outcomes and are what differentiate us. Each **deepens a required outcome** rather than adding an unrequested feature.

### 6.1 Idle Capital Recovery Engine — the flagship

Utilisation and value (§5.3) **joined against open requests** (§7). Output is not a diagnosis, it is a **transaction**:

> **EQX1001 · Excavator · S003**
> Declared 8 hrs/day at check-in. Running 1.5. **81% below declared need**, 15 days.
> **Site S002 has an open Excavator request** (raised 3 days ago, 40 km away).
> **Reallocating recovers ₹X and removes an estimated 3 days of wait time at S002.**
> `[Propose reallocation]  [Contact customer]  [Dismiss — reason]`

**Why no other team will build this:** it requires the request workflow, which the brief never asks for. Most teams will compute utilisation and stop at "underutilised." Almost none will anchor it to declared intent, and almost none will join it to open demand.

It attacks **stranded capacity** (§4.4) directly, and it is the single feature most likely to make a dealer actual money.

### 6.2 Data Trust Score

Every asset displays confidence beside status:

```
EQX1004 · IN USE · Site S004 · Trust 42%
Last human confirmation 3 days ago · automated sources only · no operator assigned
```

Computed transparently — **no ML required**:

| Input | Effect |
|---|---|
| Time since last human confirmation (check-in / manual) | Decays over time |
| Number of independent sources currently agreeing | 3 agreeing = high; 1 = low |
| Required fields populated (site, operator, intent) | NULLs reduce |
| Active contradiction between sources | Sharp drop |

**Why this matters:** our thesis is that records drift (§1.2). Every other team will state that on a slide, then build a dashboard asserting perfect certainty. **We put the thesis in the data model.** Allocating against a stale record becomes a **visible risk** rather than an invisible one — which is misallocation, solved at the point of decision.

**Defense line:** *"A dashboard that displays stale data with full confidence is the spreadsheet problem with better styling. We show the decay."*

### 6.3 Multi-source capture with cross-validation

Three independent sources report on the same machine, with different properties:

| Source | Nature | Tells us | Blind to |
|---|---|---|---|
| **Location telemetry** | Continuous, automatic | Where it is, whether it moved | Who is responsible, what condition |
| **RFID / checkpoint** | Discrete, ambient, zero human effort | It passed this point at this time | Anything between checkpoints |
| **QR / manual check-in** | Deliberate, human, rich | Who, condition, intent, clock start | Can be skipped, delayed, or wrong |

Everyone else treats one as truth. **We treat all three as claims** — and the contradictions are the product (§5.7 Layer 3).

**Why this exists at all:** because of the company boundary (§3.3). Manual entry cannot be trusted alone precisely because the person entering it does not work for the person relying on it.

> **Positioning note:** this is *mechanism*, not headline. In the pitch it is one line describing what it **produces** (a loss caught in progress), not how it works. Judges care about the finding, not the plumbing.

### 6.4 Event-sourced core

Store **immutable events**; derive current state. Never overwrite rows.

```
REQUESTED · VALIDATED · ALLOCATED · DISPATCHED · DEPARTED
LOCATION_PING · CHECKPOINT_SCAN · CHECKED_IN · INTENT_DECLARED
USAGE_LOGGED · CONDITION_LOGGED · CHECKED_OUT
FLAG_RAISED · FLAG_DISMISSED
```

Three things fall out for free:

1. **Audit trail** — required, because two different companies share one dataset and will eventually disagree about what happened
2. **Time travel** — *"show me the fleet as it looked last Tuesday."* A striking demo moment
3. **Counterfactual replay** — exactly what the dealer **could have known** at the moment they made a bad allocation

**Defense line:** *"When the Dealer and the Customer's Site Manager disagree, a database of current values has no answer. An event log does."*

### 6.5 Learning from dismissals

Alert fatigue is the known failure mode (§5.1). We solve it visibly: when a dealer dismisses a flag, capture **one tap of reason** — *expected / already handled / incorrect*.

That is labelled data. It tunes thresholds per equipment type and per site, and gives us a metric no other team will have: **flag precision** — what fraction of raised flags led to real action.

Cheap to build (one column, one rolling ratio). It is the **only component that improves the longer the system runs**.

### 6.6 Plugin architecture

> From the session notes: *"create application then use plugins"*

Core application owns: event store, state machine, dashboard shell, auth, API layer. Everything analytical registers as a **plugin** against a fixed interface:

```python
class DetectorPlugin:
    name: str
    def evaluate(self, asset_state, event_history, intent) -> list[Flag]:
        ...
```

Plugins: signature classifier, intent-deviation, cross-source contradiction, service alerts, overrun prediction, request validator.

**Three benefits:** the three of us build in parallel without collision; new detection logic ships without touching the core; and it demonstrates deliberate architecture rather than a monolith assembled under time pressure.

---

## 7. Request → Dispatch workflow

Not in the brief, but the recommender and allocation both assume it exists. Without it we have two dashboards and **no channel between them**.

### 7.1 The seven steps

| Step | Actor | Machine state | Notes |
|---|---|---|---|
| 1 · Raise request | Site Manager | `REQUESTED` | Type, spec/tonnage, site, dates, expected daily usage |
| 2 · Validate + recommend | System → Dealer | — | Deviation check (§7.2) then ranked options (§7.3) |
| 3 · Approve + assign unit | Dealer | `ALLOCATED` | |
| 4 · Dispatch | Dealer | `IN_TRANSIT` | Departure timestamp; expected-arrival window opens |
| 5 · Confirm arrival | Site Manager | `CHECKED_IN` | **Operator assigned + intent declared** + condition logged. Rental clock starts |
| 6 · In use | — | `IN_USE` | Usage accrues; intent monitored continuously |
| 7 · Return | Site Manager + Dealer | `CHECKED_OUT` | Condition logged; rental days finalised; unit → `AVAILABLE` |

**Machine states:** `AVAILABLE · ALLOCATED · IN_TRANSIT · IN_USE · OVERDUE · IN_SERVICE · FLAGGED`

### 7.2 Request validation — closes pain point 8

Compare the request against what that site historically needed for the same job type:

> *"S002 typically takes a 20t excavator for grading jobs of this duration. You have requested 16t. Confirm?"*

Not a prediction — a **deviation flag**. This is the *"requested 16 tonnes when 20 was required"* scenario from the CAT session, caught **before dispatch** rather than discovered as downtime. Nobody else will build this.

### 7.3 Recommendation engine — Dealer only

**Availability is a HARD PRE-FILTER, not a ranking column.** A machine can never be recommended while it is rented, in transit, or due for service. This is the single most likely place a competing team's demo breaks.

**Trust is part of that filter — this closes the ghost-inventory case.** Every other detection mechanism in this system watches machines that are *out*. Nothing would otherwise watch the `AVAILABLE` pool, and a machine recorded as available but not physically at the yard is the worst form of unaccounted equipment: the recommender would confidently propose it to the next customer, and the loss is only discovered when someone goes to load it.

So: trust score decays on `AVAILABLE` machines exactly as it does on rented ones, and any unit below the trust threshold is **excluded from recommendation and flagged for yard confirmation** rather than silently offered. A machine nobody has confirmed at the yard in eleven days is not available — it is unverified.

Then rank on: utilisation ratio, service status, total hours used, fit against the structured request, proximity to site.

**Reallocation candidates:** an `IN_USE` machine flagged as severely below declared intent surfaces to the Dealer as a **reallocation option** — not auto-recommended, but visible. This is the Idle Capital Recovery Engine (§6.1) feeding the recommender.

### 7.4 "Optimize rentals" — the third challenge clause, named

The brief's challenge statement asks the system to *"predict demand, flag under-utilized assets and **optimize rentals**."* We cover the first two heavily. Optimisation happens across several features but was never named as its own claim — so we name it here, because a judge reading the brief will look for it.

**Optimising a rental means four concrete things in this system:**

| Dimension | Question | Mechanism |
|---|---|---|
| **Right machine** | Is this the best-fit available unit for the declared job? | Recommender: availability + trust hard filter, then rank on utilisation, service status, hours, spec fit, proximity (§7.3) |
| **Right duration** | Is the contracted period matched to the actual work? | Overrun prediction (§5.5) flags under-contracted rentals early; intent deviation (§5.7 L2) flags over-contracted ones — a machine at 13% of declared need is a rental that is longer or larger than the job requires |
| **Right utilisation during hire** | Is the machine earning while it is out? | Asset Value Ledger (§5.3) + Idle Capital Recovery (§6.1) |
| **Minimum idle between hires** | How long does the unit sit in the yard unearning? | Fleet idle days (§4.5) + demand forecasting driving pre-positioning (§5.6) |

**The claim, in one line:** *"Optimising a rental isn't one feature — it's making sure the right machine goes out for the right duration, earns while it's out, and doesn't sit idle when it comes back. Each of those is a different measurement, and we make all four visible."*

**Note the deliberate limit (consistent with §5.1):** we surface optimisation opportunities with their rupee value attached; we do not auto-execute reallocations or auto-adjust contracts. The dealer commits.

### 7.5 `IN_TRANSIT` — a state the schema does not have

The sample table has no transit column, so most teams will model two states: at dealer, at site. But the brief's own loss scenario lives entirely in the gap — *left A, never confirmed at B*.

We add `IN_TRANSIT` with a departure timestamp and an expected-arrival window. Breach → flagged automatically, alert to **both** Dealer and Site Manager (transit ownership is undefined in practice, so both are notified).

**Why this matters to a technical judge:** it proves we derived the data model from the **problem statement**, not from the CSV's column headers. That is the clearest possible signal of engineering judgement, and it is the difference between a team that read the brief and a team that only read the table.

---

## 8. Data model and governance

### 8.1 Data governance — three declared tiers

Mentor's rule: extra data is justifiable **if CAT actually holds it.** Put this on a slide — it converts *"we made up data"* into a governance decision.

| Tier | Contents | Defense |
|---|---|---|
| **A — Given** | The 9 columns of the sample schema | Provided in the brief |
| **B — CAT-defensible** | Location, checkpoint/RFID scans, fuel burn, fault & diagnostic codes, service-meter hours, service history, model/serial, rental contract terms | CAT machines ship with onboard telemetry and dealers run service and rental systems. **Confirm exact product names with the mentor before naming them on stage** — the capability is the point, not the branding |
| **C — Synthesised, declared** | Rental day-rates, job-type output values, generated rental history for forecasting | Stated openly on the slide with reasoning |

**The line to say:** *"We used the given schema as our core. Where we extended it, we extended only into data CAT already captures on its own machines — we didn't invent capability, we used what exists. Anything genuinely assumed is labelled as such."*

### 8.2 Entity model — agree this before anyone writes code

```
Customer
   └─< Site
         ├─< Request  (type, spec, dates, expected_daily_hours, status)
         └─< Rental ──> Equipment
                 ├─ Intent        (job_type, expected_hrs_day, expected_days)
                 ├─< UsageLog     (date, engine_hrs, idle_hrs, fuel, location)
                 ├─< ConditionLog (checkin|checkout, notes, photo_url)
                 └─ Operator

Equipment
   ├─< SourceEvent  (type: location|checkpoint|manual, payload, ts)
   └─< Flag ──< Dismissal (reason, ts)

Event  (append-only: type, entity_id, payload, ts)  ← state derived from this
```

### 8.3 Key derived values

| Value | Formula |
|---|---|
| Utilisation ratio | `engine_hrs / (engine_hrs + idle_hrs)` |
| Intent deviation | `1 − (actual_engine_hrs_day / declared_expected_hrs_day)` |
| Idle cost | `idle_hrs × (day_rate / 24)` |
| Exposure | `Σ(idle_cost) + Σ(overdue_days × day_rate) + Σ(unaccounted_asset_value)` |
| Trust score | weighted: recency of human confirmation, source agreement, field completeness, contradiction penalty |
| Predicted overrun | `(declared_total_hrs / actual_hrs_per_day) − contracted_days` |

---

## 9. Tech stack

| Layer | Choice | Justification |
|---|---|---|
| Frontend | **React + Vite + TailwindCSS** | Two dashboards sharing a component library; fast iteration |
| Charts | **Recharts** | Utilisation trends, forecast, exposure breakdown |
| Backend | **FastAPI (Python)** | Async; **auto-generated OpenAPI docs give us the "API" deliverable for free**; analytics are Python-native |
| Database | **PostgreSQL** | Append-only event table + derived materialised views. SQLite acceptable fallback |
| Live updates | **WebSocket** (FastAPI native) | Makes "real-time" real in the demo |
| Analytics | **pandas, scikit-learn, statsmodels** | Ratios, signature rules, IsolationForest, seasonal baseline |
| Simulator | **Standalone Python service** | Emits location, checkpoint and usage events into the store |
| Auth | **JWT, two roles** | Enforces the §3.5 access matrix |

**Deliberately NOT used:** Kafka, Spark, microservices, cloud IoT platforms, LLM APIs, deep learning.

**Justification, per the session note *"only use tools that are actually used":*** every excluded item would need a justification we cannot honestly give at this data volume and timeline. An unexplainable component is worse than an absent one. When a judge asks *"why this stack?"*, the answer is: *"we can each explain every line of it."*

---

## 10. Three-way feature split

Split **by feature, end to end.** Each person owns their features from database through API through UI. Nobody is "the backend person" or "the one who did CSS" — each of us can defend a complete, coherent claim.

### Hour 0–2 · Shared foundation — build together, then split

**Nobody starts their module until these are agreed and committed:**

| Item | Owner | Notes |
|---|---|---|
| Entity model (§8.2) | All three, agreed together | The one thing that cannot be refactored cheaply |
| Event store + append-only table | A leads, others review | |
| Machine state machine (7 states) | A leads | |
| Auth + two roles + access scoping | C leads | |
| API contract — **frozen** | All three | Three people against a moving contract is how we lose hours |
| Dashboard shell + routing | C leads | Empty layout the others plug into |
| Seed data generator (~60 assets, 6 sites, seeded from the real 7 rows) | A leads | |
| Plugin interface definition (§6.6) | B leads | |

---

### Person A — Lifecycle & Capture
**Owns the write path: everything that puts truth into the system.**

| # | Feature | Scope |
|---|---|---|
| A1 | **Request → Dispatch workflow** (§7.1) | Both UIs, all 7 states, transitions |
| A2 | **Check-in / Check-out + Intent Capture** (§5.2) | Scan or manual, mandatory operator, intent form, condition + photo. Target: under 30 s |
| A3 | **Usage Logging** (§5.3) | Raw capture: runtime, fuel, idle, location |
| A4 | **`IN_TRANSIT` + arrival window** (§7.5) | Departure timestamp, breach detection |
| A5 | **Source simulator** | Location pings, checkpoint scans, usage records; **injectable contradiction scenarios for the demo** |
| A6 | **Event store + time-travel query** | `GET /fleet/state?at=<ts>` |

**Interface A owes the others:** current-state projection API + event query, **frozen by hour 3**
**Demo moments:** the check-in flow (step 6), and rewinding the fleet to a past timestamp (step 13)

---

### Person B — Detection & Alerts
**Owns everything that raises a flag.**

| # | Feature | Scope |
|---|---|---|
| B1 | **Anomaly Detection — 3 layers** (§5.7) | Signature classifier, intent deviation, cross-source contradiction |
| B2 | **Overdue Alerts + escalation** (§5.5) | T-7 / T-2 / T-0 / overdue tiers, recipient widening |
| B3 | **Overrun prediction** (§5.5) | Trajectory vs. declared intent vs. contract |
| B4 | **Data Trust Score** (§6.2) | Decay function, source agreement, contradiction penalty |
| B5 | **Cost / exposure engine** (§5.7) | Day-rate model, idle cost, fleet exposure headline |
| B6 | **Dismissal feedback + flag precision** (§6.5) | Reason capture, threshold tuning, precision metric |
| B7 | **Service alerts** | Engine-hour accumulation, fuel-burn drift, fault codes |
| B8 | **Alert centre UI** | Tiered display, one-tap actions |

**Interface B owes the others:** `/flags`, `/trust`, `/exposure` — **frozen by hour 3**
**Demo moments:** intent-deviation flag (step 7), loss-from-contradiction (step 9)

---

### Person C — Decision & Insight
**Owns everything that helps someone decide.**

| # | Feature | Scope |
|---|---|---|
| C1 | **Asset Dashboard / Decision Queue** (§5.1) | Both roles, exposure headline, needs-attention sort, collapse-healthy, empty state |
| C2 | **Idle Capital Recovery Engine** (§6.1) | Join utilisation × intent deviation × open requests × proximity |
| C3 | **Recommendation engine** (§7.3) | Availability hard filter → multi-factor rank |
| C4 | **Request validator** (§7.2) | Historical deviation check |
| C5 | **Summary Reporting** (§5.4) | Comparative, benchmarked, role-scoped |
| C6 | **Demand Forecasting** (§5.6) | Seasonal baseline → pre-positioning output with wait-time-saved |
| C7 | **Live layer** | WebSocket subscription, optimistic UI |

**Demo moments:** the Decision Queue itself, and the recovery proposal (step 8)

---

### Why this split is fair to present

Each person can make a distinct engineering claim under questioning:

- **A:** *"I built the capture layer — including intent declaration, which is what makes every threshold in this system defensible."*
- **B:** *"I built the detection engine — including findings that no single data source could produce alone."*
- **C:** *"I built the decision surfaces — including the engine that turns idle capital into a reallocation with a rupee value."*

---

## 11. Build sequence and timeline

| Phase | Hours | Work | Exit criterion |
|---|---|---|---|
| **0 · Foundation** | 0–2 | §10 shared foundation. API contract frozen | Fleet state reconstructible from events at any timestamp |
| **1 · Capture** | 2–6 | A1–A5. Simulator running. C's shell renders A's data | Operator ID never NULL after check-in; request completes to dispatch |
| **2 · Visibility** | 6–9 | C1, C7, B4. Both dashboards role-scoped, trust visible | Every screen element answers *"what decision changes because of this?"* |
| **3 · Detection** | 9–13 | B1–B3, B5, B6, B8 | Every flag carries cause + action + ₹; ≥1 flag derivable **only** from cross-source disagreement |
| **4 · Intelligence** | 13–16 | C2, C3, C4, B7, C5 | Zero recommendations of unavailable machines |
| **5 · Forecast** | 16–18 | C6, A6 time-travel UI | Output names site + type + window + estimated wait saved |
| **6 · Demo prep** | 18–20 | Rehearse §12 end to end | Full lifecycle runs without intervention |

Each phase is **independently demonstrable**, so the plan survives slippage. If time runs short, forecasting degrades to a baseline and reporting to core aggregates — both are *consumers* of the data layer, so neither compromises what precedes it.

---

## 12. Demo script — one machine's lifecycle

**Not a tour of screens.** One narrative that exercises every module and proves the features are one system rather than eleven tabs.

| # | Beat | Proves |
|---|---|---|
| 1 | Site Manager raises a request — *20t excavator, S004, 14 days* | Request workflow (A1) |
| 2 | **Request validator** checks it against site history | Pain point 8 (C4) |
| 3 | Dealer sees ranked recommendations; unavailable and due-for-service units already filtered out | Availability as hard filter (C3) |
| 4 | Allocate → dispatch → `IN_TRANSIT`, arrival window opens | State machine (A4) |
| 5 | **Deliberately breach the window** → transit alert to both dashboards | Loss detection (A4/B2) |
| 6 | Checkpoint scan, then check-in: operator assigned, **intent declared — 8 hrs/day**, condition photo → **trust jumps to 94%** | Intent capture + trust (A2/B4) |
| 7 | Usage accrues at 1.5 hrs/day → **intent-deviation flag: 81% below declared need** | The flagship innovation (B1) |
| 8 | **Idle Capital Recovery fires:** S002 has an open request; reallocating recovers ₹X and removes 3 days wait | The flagship innovation (C2) |
| 9 | **Contradiction injected:** location changes with no check-out logged → *possible loss*, ranked top by cost | Cross-source detection (B1) |
| 10 | Dealer dismisses a low-value flag with a reason → threshold tunes | Learning loop (B6) |
| 11 | T-2 alert fires ahead of deadline; overrun predicted | Pre-emptive alerting (B2/B3) |
| 12 | Check-out; value ledger closes; forecast updates | Value ledger (A3/C6) |
| 13 | **Close on time travel** — rewind to step 4, show what the dealer knew when they allocated | Event sourcing (A6) |

**Steps 7, 8 and 9 are what the judges will remember.** Build toward them.

---

## 13. Decision log — what we rejected, and why

**Read this before proposing changes.** These were considered and deliberately excluded.

| Rejected | Why |
|---|---|
| **Weather + economic trend inputs to forecasting** | Fails all three data tiers. No historical series exists to validate that they improve anything. Adds two external API dependencies and unbounded failure modes to a prediction we cannot test |
| **Deep learning / trained ML models** | Seven rows, no time series. It would be theatre and a CAT engineer would spot it immediately. We build explainable statistics with a stated upgrade path instead |
| **"Dealer deliberately under-serves customers" reading of misallocation** | Unsupported by the brief, unfalsifiable, insulting to the judges (who are CAT), and unfixable by any tracking system. We use the neutral information-failure reading (§4.4) |
| **Recommendation engine on the Site Manager dashboard** | A dealer-built recommender inside the customer's dashboard is a sales tool wearing an advisor's badge. Destroys trust in every screen |
| **Separate "dealer admin" and "fleet manager" personas** | In a small dealer branch it is one person. We separate the two *functions* in the UI instead (§3.4) |
| **Prescriptive dashboard ("recall this machine")** | The dealer has context we lack. A confident wrong instruction costs the user; a suggestion with exposed reasoning does not (§5.1) |
| **Continuous-GPS geofencing with boundary polygons** | We keep location telemetry, but the brief specifies QR/RFID as the check mechanism. Presence is confirmed by checkpoint + human scan; location cross-validates. This also makes trust scoring load-bearing rather than decorative |
| **Kafka / Spark / microservices** | Cannot be justified at this data volume or explained under questioning in the time available |
| **Multi-source reconciliation as the headline pitch** | It is good engineering but reads as plumbing. It stays in as *mechanism*, described by what it produces. The headline is the Idle Capital Recovery Engine |

---

## 14. Gotchas that will break the build

**Read this list before writing any code. Each of these silently breaks something.**

1. **Check-In = rental START. Check-Out = rental END.** Hotel convention. Getting it backwards inverts every rental-day calculation and every overdue alert. Verified against all 7 rows (§2.2).
2. **EQX1005 is the BEST asset, not underused.** 8 engine / 0 idle = 100% utilisation.
3. **NULL operator = EQX1002 and EQX1007 ONLY.** EQX1006 is Grader / S001 / OP114.
4. **Availability is a HARD FILTER, not a ranking column.** Never recommend a rented, in-transit or in-service machine.
5. **Operator ID is MANDATORY at check-in.** Without it, the "unassigned equipment" anomaly named in the brief is permanently undetectable.
6. **Intent capture is MANDATORY at check-in.** Without it, every underutilisation threshold becomes arbitrary and indefensible.
7. **Freeze the API contract by hour 3.** Three people building against a moving contract is the most likely way we lose hours.
8. **Agree the entity model together before anyone writes code.** It is the one thing that cannot be refactored cheaply.
9. **Utilisation is a ratio, never raw hours.** `engine / (engine + idle)`.
10. **Never frame the Dealer as the villain.** They are the judges.
11. **Every synthesised field must be declared on a slide.** Invented-and-declared is defensible. Invented-and-hidden collapses under one question.
12. **The Site Manager must get value back.** If check-in has nothing in it for them, real-world adoption fails — and that is the first question a CAT operations person will ask.

---

## 15. Forward-looking — named, not built

Saying these out loud and explicitly scoping them out signals we know the difference between what is buildable now and what needs data maturity we do not have.

- **ML anomaly baselines** — replacing our rules once real per-equipment-type distributions exist (~12 months, 50+ assets)
- **Predictive maintenance** — the engine-hour data we already log is the input for service scheduling
- **Route and pre-positioning optimisation** — reducing transit time, not just detecting breaches
- **Cross-dealer network visibility** — current scope is one dealer; the network view is the natural extension
- **External demand signals** (weather, economic indicators) — genuinely useful at data maturity, unvalidatable today
- **Operator performance analytics** — mentor confirmed dealer visibility is acceptable; out of scope for time
- **Bulk / kit-level check-in for small tools** — the brief says *"machinery and tools"*; we model machinery, and the data model accommodates tools as telemetry-less equipment (§4.7). Per-item scanning of high-count low-value items needs a different UX than per-machine check-in

---

## 16. Open items

| # | Item | Owner | By when |
|---|---|---|---|
| 1 | Confirm Tier B field names and CAT system names with the mentor, so we name them precisely on stage rather than approximately | — | Before slides |
| 2 | Agree the day-rate assumption for cost ranking, and put the number on a slide | — | Before Phase 3 |
| 3 | Fill in the three module owner names in §10 | — | Now |
| 4 | Agree entity model + freeze API contract | All three | Hour 2–3 |

---

## Appendix — the one-liners

Memorise these. They are what we say when asked.

| Question | Answer |
|---|---|
| What are you building? | *"Every other team builds a system that reports what happened. We build one that prices what it's costing and tells the dealer which machine to move to recover it."* |
| What's the real problem? | *"A spreadsheet row is correct the moment it's written and increasingly wrong after. Our job is to shrink the gap between what's real and what's recorded — and act before the gap costs anything."* |
| Why is your dashboard different? | *"A dashboard that shows stale data with full confidence is the spreadsheet problem with better styling. We show the decay."* |
| How do you know a machine is underused? | *"We don't guess a threshold. The customer tells us at check-in what they need it for. We measure against their own number."* |
| Why no ML? | *"Seven rows and no time series. We built explainable statistics that work at this data volume, and stated exactly what data density the model upgrade needs."* |
| What about misallocation? | *"It isn't a judgement failure, it's an information failure. We don't make the allocation decision — we make sure it's made against something true."* |
| Why event sourcing? | *"When the dealer and the customer's site manager disagree, a database of current values has no answer. An event log does."* |
