# schemas.py -- ALL Pydantic request/response shapes. Frozen at H0:45 (Build Spec S5).
# Addendum B: no endpoint schema/query accepts role or site_id from the client --
# scope is derived server-side from the session (security.py), never from the request.
# Addendum A Gap 1: EquipmentView carries "value" -- the earn side, not just idle cost.

from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, ConfigDict, Field


# ---------- Auth (Addendum B) ----------

class LoginIn(BaseModel):
    username: str
    password: str


class LoginOut(BaseModel):
    role: str
    name: str


# ---------- Requests / lifecycle (Person A) ----------

class RequestIn(BaseModel):
    site_id: str
    equipment_type: str
    min_spec_tonnes: float
    start_date: datetime
    end_date: datetime
    expected_hours_day: float


class RequestCreateOut(BaseModel):
    request_id: int
    status: str
    validation_note: Optional[str] = None


class RequestView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    site_id: str
    equipment_type: str
    min_spec_tonnes: float
    start_date: datetime
    end_date: datetime
    expected_hours_day: float
    status: str
    allocated_equipment_id: Optional[str] = None
    validation_note: Optional[str] = None
    created_at: datetime


class AllocateIn(BaseModel):
    equipment_id: str


class OkStatusOut(BaseModel):
    ok: bool
    status: str


class DispatchOut(BaseModel):
    ok: bool
    expected_arrival_by: datetime


class CheckinIn(BaseModel):
    operator_id: str = Field(..., min_length=1)     # MANDATORY -- Build Spec S11 gotcha 5
    site_id: str
    job_type: Literal["EXCAVATION", "LOADING", "GRADING", "HAULING", "STANDBY"]
    expected_hours_day: float = Field(..., gt=0)     # MANDATORY intent -- gotcha 6
    expected_days: int = Field(..., gt=0)
    condition_notes: Optional[str] = None
    photo_b64: Optional[str] = None

class CheckinOut(BaseModel):
    ok: bool
    rental_id: int

class CheckoutIn(BaseModel):
    condition_notes: Optional[str] = None
    photo_b64: Optional[str] = None


class CheckoutOut(BaseModel):
    ok: bool
    rental_days: int


class UsageIn(BaseModel):
    engine_hours: float = Field(..., ge=0)
    idle_hours: float = Field(..., ge=0)
    fuel_liters: float = Field(..., ge=0)


class UsageOut(BaseModel):
    ok: bool


# ---------- Equipment / fleet ----------

class IntentView(BaseModel):
    job_type: str
    expected_hours_day: float
    expected_days: int


class ValueLedger(BaseModel):
    """Addendum A Gap 1 -- the earn side. Every line is arithmetic a dealer can verify by hand."""
    rental_days: int
    revenue_earned_inr: int
    productive_value_inr: int
    idle_cost_inr: int
    fuel_cost_inr: int
    net_contribution_inr: int
    utilisation: float


class EquipmentView(BaseModel):
    id: str
    type: str
    spec_tonnes: float
    status: str
    site_id: Optional[str] = None
    site_name: Optional[str] = None
    operator_id: Optional[str] = None
    customer_id: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    day_rate_inr: int
    engine_hours_day: float
    idle_hours_day: float
    utilisation: float
    intent: Optional[IntentView] = None
    intent_deviation: Optional[float] = None
    rental_days_elapsed: Optional[int] = None
    expected_return_at: Optional[datetime] = None
    check_in_at: Optional[datetime] = None
    dispatched_at: Optional[datetime] = None
    trust_score: float
    open_flags: int
    exposure_inr: int
    value: Optional[ValueLedger] = None            # Addendum A Gap 1, contract change at H0


class EquipmentDetail(EquipmentView):
    condition_logs: list[dict] = Field(default_factory=list)
    usage_history: list[dict] = Field(default_factory=list)
    open_flag_list: list[dict] = Field(default_factory=list)
    service_due_in_hours: Optional[float] = None


# ---------- Detection / flags (Person B) ----------

class FlagEvidence(BaseModel):
    model_config = ConfigDict(extra="allow")


class FlagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    equipment_id: str
    flag_type: str
    diagnosis: str
    action: str
    severity: str
    exposure_inr: int
    evidence: dict = Field(default_factory=dict)
    audience: str
    status: str
    dismissed_reason: Optional[str] = None
    created_at: datetime


class DismissIn(BaseModel):
    reason: Literal["EXPECTED", "HANDLED", "INCORRECT"]


class DismissOut(BaseModel):
    ok: bool


class ExposureOut(BaseModel):
    total_inr: int
    by_type: dict[str, int]
    count: int


class AlertOut(BaseModel):
    equipment_id: str
    tier: str
    audience: str
    message: str
    exposure_inr: int = 0


class TrustOut(BaseModel):
    score: float
    components: dict[str, float]


class DetectRunOut(BaseModel):
    flags_raised: int


class FlagPrecisionOut(BaseModel):
    """Addendum A Gap 4."""
    precision: float
    acted: int
    incorrect: int
    total: int


# ---------- Decision (Person C) ----------

class DashboardOut(BaseModel):
    exposure: int
    decisions: list[FlagOut]
    healthy_count: int
    fleet_summary: dict


class RecoveryProposal(BaseModel):
    equipment_id: str
    type: str
    current_site: Optional[str] = None
    utilisation: float
    intent_deviation: float
    idle_cost_accrued_inr: int
    matched_request_id: int
    matched_site: str
    distance_km: float
    request_age_days: int
    wait_days_saved: int
    recovery_value_inr: int
    rationale: str


class RecommendationCandidate(BaseModel):
    equipment_id: str
    type: str
    spec_tonnes: float
    score: float
    freshness: float
    historical_util: float
    proximity_km: float
    trust: float


class RecommendationsOut(BaseModel):
    candidates: list[RecommendationCandidate]
    filtered_out_count: int
    filtered_out_reasons: dict[str, int] = Field(default_factory=dict)


class ValidateRequestIn(BaseModel):
    site_id: str
    equipment_type: str
    spec_tonnes: float


class ValidateOut(BaseModel):
    ok: bool
    note: Optional[str] = None


class ReportsSummaryOut(BaseModel):
    by_site: list[dict]
    by_type: list[dict]
    downtime_by_cause: dict[str, int]
    fleet_net_contribution_inr: int
    worst5_net_contributors: list[dict]
    customer_summary: list[dict]


class DowntimeOut(BaseModel):
    """Addendum A Gap 2 -- three kinds of downtime, different owners."""
    machine_days: int
    machine_by_cause: dict[str, int]
    site_days: int
    fleet_idle_cost_inr: int


class BenchmarkOut(BaseModel):
    my_site_utilisation: float
    regional_avg_utilisation: float
    percentile_rank: int


class ForecastRow(BaseModel):
    model_config = {"protected_namespaces": ()}
    equipment_type: str
    site_id: str
    week_start: datetime
    predicted_units: float
    actual_units: Optional[float] = None
    model_used: str = "TimeGPT-1.5 + FRED Macro Data"
    macro_interest_rate: float = 6.5
    macro_construction_index: float = 112.4
    error: Optional[float] = None
    corrected_units: float
    confidence: str
    narrative: str


# ---------- Simulator injectors ----------

class AdvanceOut(BaseModel):
    ok: bool
    days_advanced: int
    simulated_now: datetime
