# config.py -- every threshold lives here. Judges will ask "why that number?"
#             Having them in one tunable file is the answer.

DAY_RATES_INR = {"Excavator": 18000, "Bulldozer": 22000, "Crane": 35000, "Grader": 14000}
WAIT_COST_PER_DAY_INR = 25000      # customer-side cost of a stalled site

UNDERUTIL_RATIO       = 0.40       # engine/(engine+idle) below this = weak
INTENT_DEVIATION_FLAG = 0.50       # 50% below declared need
MIN_DAYS_BEFORE_FLAG  = 3          # short idle = phase gap, not a problem
ZERO_ENGINE_EPS        = 0.5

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

# Addendum A -- Gap 1: Asset Value Ledger
JOB_OUTPUT_VALUE_INR_PER_HOUR = {
    "EXCAVATION": 4200, "LOADING": 3400, "GRADING": 3000,
    "HAULING": 2800, "STANDBY": 0,
}
FUEL_RATE_INR_PER_L = 95

# Simulator and detector loops (Addendum B S2.3 -- in-process asyncio tasks)
SIMULATOR_TICK_SECONDS = 20   # 20s = 1 simulated day
DETECTOR_SWEEP_SECONDS = 30

# Auth (Addendum B 1.2)
LOGIN_MAX_FAILURES = 5
LOGIN_LOCKOUT_MINUTES = 5
SESSION_MAX_AGE_SECONDS = 8 * 3600

FLAG_TYPES = [
    "UNACCOUNTED", "GHOST_INVENTORY", "BREAKDOWN_OR_OVERORDER",
    "UNDERUTILISED", "UNTRACKED_OPERATOR", "INTENT_DEVIATION",
    "POSSIBLE_LOSS", "ARRIVED_UNCONFIRMED", "RETURNED_BUT_RUNNING",
    "TRANSIT_BREACH", "OVERDUE", "PREDICTED_OVERRUN", "SERVICE_DUE",
    "STATISTICAL_OUTLIER",
]

EQUIPMENT_STATES = ["AVAILABLE", "ALLOCATED", "IN_TRANSIT", "IN_USE", "OVERDUE", "IN_SERVICE"]
