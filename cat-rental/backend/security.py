# security.py -- Principal, session auth, tenancy scoping. Addendum B S1.2/S1.3.
# The single chokepoint for cross-company isolation. Scope comes from the session,
# NEVER from the query string -- no endpoint anywhere accepts role or site_id from
# the client (Addendum B contract change).

from dataclasses import dataclass
from datetime import datetime

from fastapi import Depends, HTTPException, Request
from passlib.context import CryptContext
from sqlalchemy.orm import Query

from models import Site, Equipment

pwd_context = CryptContext(schemes=["bcrypt"])


@dataclass
class Principal:
    uid: int
    role: str
    customer_id: str | None
    site_ids: list[str]


def get_principal(request: Request) -> Principal:
    s = request.session
    if not s.get("uid"):
        raise HTTPException(401, "Not authenticated")
    return Principal(s["uid"], s["role"], s.get("customer_id"), s.get("site_ids", []))


def require_dealer(p: Principal = Depends(get_principal)) -> Principal:
    """Addendum B S1.4 -- a Site Manager never sees forecasting, recovery, the
    recommender, or fleet-wide exposure."""
    if p.role != "DEALER":
        raise HTTPException(403, "Dealer access required")
    return p


def require_site_manager(p: Principal = Depends(get_principal)) -> Principal:
    if p.role != "SITE_MANAGER":
        raise HTTPException(403, "Site manager access required")
    return p


def scope_equipment(q: Query, p: Principal) -> Query:
    """The single chokepoint for cross-company isolation."""
    if p.role == "DEALER":
        return q                                          # own fleet, all of it
    return q.join(Site, Equipment.current_site_id == Site.id).filter(
        Site.customer_id == p.customer_id,
        Equipment.current_site_id.in_(p.site_ids),
    )


def scope_site_ids(p: Principal) -> list[str] | None:
    """Returns None for a dealer (no restriction) or the allowed site id list for a
    site manager. Used by endpoints that filter flags/requests/reports by site."""
    if p.role == "DEALER":
        return None
    return p.site_ids


def assert_can_view_equipment(eq: Equipment | None, p: Principal) -> Equipment:
    """Object-level check. Returns 404, not 403 -- never confirm a resource exists
    to a principal who isn't allowed to see it (Addendum B S1.3)."""
    if eq is None:
        raise HTTPException(404, "Not found")
    if p.role == "DEALER":
        return eq
    if eq.current_site_id not in p.site_ids:
        raise HTTPException(404, "Not found")
    return eq


def assert_can_view_site(site_id: str, p: Principal):
    if p.role == "DEALER":
        return
    if site_id not in p.site_ids:
        raise HTTPException(404, "Not found")


def flags_audience_for(p: Principal) -> list[str]:
    """Flag.audience filter -- a Site Manager receives only flags they can act on,
    never a commercial judgement about their employer (master doc S3.5b)."""
    if p.role == "DEALER":
        return ["DEALER", "BOTH"]
    return ["SITE_MANAGER", "BOTH"]
