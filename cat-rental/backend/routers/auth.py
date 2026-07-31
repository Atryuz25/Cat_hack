# routers/auth.py -- Addendum B S1.2. Owner: C.

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

import events
from config import LOGIN_MAX_FAILURES, LOGIN_LOCKOUT_MINUTES
from db import get_db
from events import now
from models import User
from schemas import LoginIn, LoginOut
from security import pwd_context, get_principal, Principal

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    u = db.query(User).filter_by(username=body.username).first()

    if u and u.locked_until and u.locked_until > now():
        raise HTTPException(429, "Too many attempts. Try again shortly.")

    if not u or not pwd_context.verify(body.password, u.password_hash):
        if u:
            u.failed_attempts += 1
            if u.failed_attempts >= LOGIN_MAX_FAILURES:
                u.locked_until = now() + timedelta(minutes=LOGIN_LOCKOUT_MINUTES)
            db.commit()
        # Identical message whether or not the username exists -- no account enumeration.
        raise HTTPException(401, "Invalid credentials")

    u.failed_attempts = 0
    u.locked_until = None
    db.commit()

    request.session.clear()
    request.session.update({
        "uid": u.id, "role": u.role,
        "customer_id": u.customer_id, "site_ids": u.site_ids or [],
    })
    events.append(db, "USER", str(u.id), events.LOGIN_SUCCESS,
                  {"ip": request.client.host if request.client else None}, u.role, u.id)
    db.commit()
    return LoginOut(role=u.role, name=u.username)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@router.get("/me")
def me(p: Principal = Depends(get_principal)):
    return {"role": p.role, "customer_id": p.customer_id, "site_ids": p.site_ids}
