# ws.py -- WebSocket hub. Addendum B S2.4, replaces 5s polling.
# One hook in routers -- every meaningful state change broadcasts, because the
# system is already event-sourced. Fallback: flip to a 5s client-side poll if WS
# misbehaves; the UI is identical either way (frontend work is deferred for now).

from fastapi import WebSocket, WebSocketDisconnect


class Hub:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, msg: dict):
        for ws in list(self.active):
            try:
                await ws.send_json(msg)
            except Exception:
                self.disconnect(ws)


hub = Hub()
