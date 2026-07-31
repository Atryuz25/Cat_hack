# main.py -- FastAPI app, CORS, router mounting, startup hooks. Owner: A.
# Background work: two in-process asyncio task loops (Addendum B S2.3).

import asyncio
import logging
import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from config import SIMULATOR_TICK_SECONDS, DETECTOR_SWEEP_SECONDS, SESSION_MAX_AGE_SECONDS
from db import Base, engine, SessionLocal, enforce_append_only
import events as ev
from engine.plugins import run_all_detectors
import simulator as sim
from ws import hub

from routers import auth, lifecycle, fleet, detection, decision, sim as sim_router

log = logging.getLogger("uvicorn.error")

app = FastAPI(title="CAT Smart Rental Tracking System", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("FRONTEND_ORIGIN", "http://localhost:5173")],
    allow_credentials=True,   # required for session cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

# Addendum B S1.2 -- signed session cookies. One server, no third-party consumers;
# stateless tokens buy nothing here and cost key rotation and revocation complexity.
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ.get("SESSION_SECRET", "dev-only-change-me"),
    https_only=False,   # True in production
    same_site="lax",
    max_age=SESSION_MAX_AGE_SECONDS,
)

app.include_router(auth.router)
app.include_router(lifecycle.router)
app.include_router(fleet.router)
app.include_router(detection.router)
app.include_router(decision.router)
app.include_router(sim_router.router)


@app.on_event("startup")
async def startup():
    # Schema is managed by Alembic (Addendum B S2.1). create_all() is kept only
    # as a fallback for SQLite local dev when Alembic hasn't been run.
    from db import DATABASE_URL
    if DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    enforce_append_only()   # Addendum B S1.5 -- idempotent, defence-in-depth
    asyncio.create_task(simulator_loop())
    asyncio.create_task(detector_loop())


async def simulator_loop():
    while True:
        try:
            with SessionLocal() as db:
                ev.advance_clock(1)   # 20s tick = 1 simulated day (Build Spec S6.13)
                sim.tick(db)
            await hub.broadcast({"type": "fleet_updated"})
        except Exception as e:
            log.exception(e)   # never let the loop die
        await asyncio.sleep(SIMULATOR_TICK_SECONDS)


async def detector_loop():
    while True:
        try:
            with SessionLocal() as db:
                n = run_all_detectors(db)
                if n:
                    await hub.broadcast({"type": "flags_updated", "count": n})
        except Exception as e:
            log.exception(e)
        await asyncio.sleep(DETECTOR_SWEEP_SECONDS)


@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    if not websocket.session.get("uid"):
        await websocket.close(code=1008)
        return
    await hub.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(websocket)


@app.get("/api/health")
def health():
    return {"ok": True}
