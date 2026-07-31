# engine/signatures.py -- Detection Layer 1: signature classifier. Build Spec S6.1. Owner: B.
# Duration is a discriminating field, not decoration: zero engine hours for two days
# is a phase gap, for two weeks it is a breakdown. This is what "use the historical
# data" means in practice -- a current-values table cannot answer *how long*.

from collections import namedtuple
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from config import UNDERUTIL_RATIO, MIN_DAYS_BEFORE_FLAG, ZERO_ENGINE_EPS, TRUST_GHOST_THRESHOLD
from engine.trust import hours_since
from engine.util import UsageStats, utilisation
from models import Equipment, Rental, Intent, SystemConfig
from db import SessionLocal

SignatureResult = namedtuple("SignatureResult", ["flag_type", "severity", "diagnosis", "action"])


def classify(eq: Equipment, rental: Rental | None, intent: Intent | None,
             usage: UsageStats, trust: float, days: int, now: datetime) -> SignatureResult | None:
    e, i = usage.avg_engine, usage.avg_idle

    # ghost inventory -- the AVAILABLE pool nobody else watches
    if eq.status == "AVAILABLE" and trust < TRUST_GHOST_THRESHOLD:
        hrs = hours_since(eq.last_human_confirm_at, now)
        return SignatureResult(
            "GHOST_INVENTORY", "CRITICAL",
            f"Recorded available but unconfirmed at yard for {hrs:.0f}h.",
            "Confirm physically before offering to a customer",
        )

    # unaccounted -- the EQX1002 / EQX1007 signature
    if eq.status in ("IN_USE", "OVERDUE") and (
        not eq.current_site_id or not rental or not rental.operator_id
    ):
        return SignatureResult(
            "UNACCOUNTED", "CRITICAL",
            "On hire with no site and/or no operator assigned. Never ran.",
            "Locate immediately",
        )

    if e < ZERO_ENGINE_EPS and i < ZERO_ENGINE_EPS:
        return SignatureResult(
            "UNACCOUNTED", "CRITICAL",
            "No engine and no idle hours recorded.", "Locate",
        )

    # SUPPRESSIONS -- this is why our false-positive rate is low
    if intent and intent.job_type == "STANDBY":
        return None                                    # declared standby is not a fault
    if e < ZERO_ENGINE_EPS and days < MIN_DAYS_BEFORE_FLAG:
        return None                                    # awaiting project phase

    if e < ZERO_ENGINE_EPS and days >= MIN_DAYS_BEFORE_FLAG:
        return SignatureResult(
            "BREAKDOWN_OR_OVERORDER", "HIGH",
            f"Zero engine hours for {days} days with operator and site assigned.",
            "Service check or confirm the unit is still needed",
        )

    if e > 4 and rental and not rental.operator_id:
        return SignatureResult(
            "UNTRACKED_OPERATOR", "MEDIUM",
            "Machine working with no operator assigned.", "Assign operator at site",
        )

    util = utilisation(e, i)
    
    with SessionLocal() as db:
        config = db.query(SystemConfig).filter(SystemConfig.key == "IDLE_THRESHOLD").first()
        threshold = config.value_float if config else UNDERUTIL_RATIO
        
    if util < threshold and days >= MIN_DAYS_BEFORE_FLAG:
        return SignatureResult(
            "UNDERUTILISED", "MEDIUM",
            f"Utilisation {util:.0%} over {days} days.", "Consider reallocation",
        )
    return None


def detect_statistical_outliers(fleet_df: pd.DataFrame, contamination: float = 0.08) -> pd.Series:
    """Layer 1b (Addendum B S2.5). Catches outliers the hand-written rules don't
    anticipate. Rules give explainability; the model gives coverage. Flags from this
    path are labelled STATISTICAL_OUTLIER so we never present it as a diagnosis it
    can't make -- it says "unusual", never "why".

    fleet_df must have columns: engine_hours, idle_hours, utilisation, rental_days.
    Returns a boolean Series aligned to fleet_df.index, True where IsolationForest
    flags the row as an outlier."""
    cols = ["engine_hours", "idle_hours", "utilisation", "rental_days"]
    if len(fleet_df) < 10:
        return pd.Series([False] * len(fleet_df), index=fleet_df.index)
    X = fleet_df[cols].fillna(0.0).to_numpy()
    iso = IsolationForest(contamination=contamination, random_state=42)
    pred = iso.fit_predict(X)
    return pd.Series(pred == -1, index=fleet_df.index)
