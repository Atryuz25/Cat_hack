# engine/validate.py -- Request validator, closes pain point 8. Build Spec S6.10.
# Owner: C. Not a prediction -- a deviation flag against what this site historically
# needed for the same equipment type.

import pandas as pd

from config import REQUEST_DEVIATION_THRESHOLD
from models import Request, Site


def validate_request(db, site_id: str, equipment_type: str, spec_tonnes: float) -> tuple[bool, str | None]:
    hist = (
        db.query(Request.min_spec_tonnes)
        .filter(Request.site_id == site_id, Request.equipment_type == equipment_type)
        .all()
    )
    if len(hist) < 3:
        return True, None

    typical = pd.Series([h[0] for h in hist]).median()   # median: robust to outlier jobs
    if typical <= 0:
        return True, None

    deviation = abs(spec_tonnes - typical) / typical
    if deviation <= REQUEST_DEVIATION_THRESHOLD:
        return True, None

    site = db.get(Site, site_id)
    site_name = site.name if site else site_id
    note = (
        f"{site_name} typically requests {typical:.0f}t for {equipment_type} jobs. "
        f"You requested {spec_tonnes:.0f}t. Confirm?"
    )
    return True, note   # not a rejection -- a flag shown to the dealer at allocation
