# engine/trust.py -- Build Spec S6.4. Owner: B.
# Runs on EVERY asset including AVAILABLE ones -- that is the ghost-inventory fix,
# and it is what the recommender's hard filter uses (recommend.py).

from datetime import datetime

from config import TRUST_DECAY_HOURS, TRUST_CONTRADICTION_PENALTY
from models import Equipment, Rental, Intent


def hours_since(dt: datetime | None, now: datetime) -> float:
    if dt is None:
        return TRUST_DECAY_HOURS * 10   # never confirmed -> fully decayed
    if now.tzinfo is not None and dt.tzinfo is None:
        now = now.replace(tzinfo=None)
    elif dt.tzinfo is not None and now.tzinfo is None:
        dt = dt.replace(tzinfo=None)
    return max((now - dt).total_seconds() / 3600.0, 0.0)


def compute_trust(eq: Equipment, active_rental: Rental | None, active_intent: Intent | None,
                   has_open_contradiction: bool, now: datetime) -> tuple[float, dict]:
    h = hours_since(eq.last_human_confirm_at or eq.created_at, now)
    recency = max(0.0, 1 - h / TRUST_DECAY_HOURS)
    agreement = min(eq.sources_seen_24h, 3) / 3

    completeness = sum([
        bool(eq.current_site_id),
        bool(active_rental and active_rental.operator_id),
        bool(active_intent),
    ]) / 3

    score = 0.40 * recency + 0.30 * agreement + 0.30 * completeness
    if has_open_contradiction:
        score -= TRUST_CONTRADICTION_PENALTY
    score = round(max(0.0, min(1.0, score)), 2)

    components = {
        "recency": round(recency, 2),
        "agreement": round(agreement, 2),
        "completeness": round(completeness, 2),
        "contradiction_penalty": TRUST_CONTRADICTION_PENALTY if has_open_contradiction else 0.0,
    }
    return score, components
