"""The local demo app: sign in as a guest, chat, see what is remembered, forget it, sign out.

    uvicorn guestmem.web:app --port 18018      (or: python -m guestmem.web)

- Identity: `POST /api/login` checks the stay reference and PIN with the simulated identity provider and sets the
  signed token in an HttpOnly, SameSite=Strict cookie. Every other call verifies that cookie (signature, expiry,
  revocation, stay still open) and builds the principal from it. Nothing in a request body can say who the guest is.
- Writes need the header `X-S18: 1`, which a cross-site form cannot send without a CORS preflight this app refuses.
- Five failed sign-ins for a stay or a client lock that stay or client for 15 minutes (same "not signed in" reply).
- Strict security headers: a CSP that allows only this origin, no framing, no referrer, no sniffing.
- The trace panel shows sub-agents, tool names and allow/deny decisions, never tool arguments or other data.

Local demo only: no TLS, so the cookie is not marked Secure unless S18_SECURE_COOKIE=1 (behind HTTPS).
"""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from guestmem import config, db, identity, llm, seed
from guestmem.agents import Coordinator
from guestmem.identity import InvalidSession, LoginRefused, Principal
from guestmem.memory import Expired, SessionStore

COOKIE = "s18_session"
STATIC = Path(__file__).resolve().parent / "static"
MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class LoginBody(BaseModel):
    stay_ref: str = Field(max_length=20)
    pin: str = Field(max_length=12)


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class Throttle:
    """Failed sign-ins per stay reference and per client, in memory (one process: a local demo)."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.failures: dict[str, list[float]] = defaultdict(list)
        self.lock = threading.Lock()

    def _recent(self, key: str) -> list[float]:
        cutoff = self.clock() - LOCK_SECONDS
        self.failures[key] = [t for t in self.failures[key] if t > cutoff]
        return self.failures[key]

    def locked(self, *keys: str) -> bool:
        with self.lock:
            return any(len(self._recent(k)) >= MAX_FAILURES for k in keys)

    def fail(self, *keys: str) -> None:
        with self.lock:
            for k in keys:
                self.failures[k].append(self.clock())

    def clear(self, *keys: str) -> None:
        with self.lock:
            for k in keys:
                self.failures.pop(k, None)


def _first_name(engine: Engine, guest_id: str) -> str:
    with engine.connect() as conn:
        name = conn.execute(select(db.guests.c.full_name).where(db.guests.c.id == guest_id)).scalar_one()
    return name.split()[0]


def _ensure_seeded(engine: Engine) -> None:
    db.init(engine)
    with engine.connect() as conn:
        empty = conn.execute(select(func.count()).select_from(db.stays)).scalar_one() == 0
    if empty:
        seed.seed(engine)


def create_app(
    engine: Engine | None = None,
    gateway: llm.ModelGateway | None = None,
    key: bytes | None = None,
    now=None,
    secure_cookie: bool | None = None,
) -> FastAPI:
    engine = engine or db.make_engine()
    _ensure_seeded(engine)
    gateway = gateway or llm.build_gateway()
    key = key or identity.session_key()
    now = now or config.now
    secure = secure_cookie if secure_cookie is not None else os.getenv("S18_SECURE_COOKIE") == "1"
    coordinator = Coordinator(engine, gateway)
    store = SessionStore(engine)
    throttle = Throttle()

    app = FastAPI(title="Stage 18 guest concierge (simulated, synthetic data)", docs_url=None, redoc_url=None)
    app.state.engine, app.state.throttle = engine, throttle

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    def principal(request: Request) -> Principal:
        token = request.cookies.get(COOKIE, "")
        try:
            return identity.verify(token, engine, key, now())
        except InvalidSession:
            raise HTTPException(401, "not signed in") from None

    def writes(x_s18: str = Header(default="")) -> None:
        if x_s18 != "1":
            raise HTTPException(403, "missing X-S18 header")

    def clear_cookie(response: Response) -> None:
        response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict", secure=secure)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return Response(status_code=204)

    @app.get("/api/demo-logins")
    def demo_logins():
        """The synthetic demo stays and PINs (test values, local demo only), without names."""
        with engine.connect() as conn:
            stays = list(conn.execute(select(db.stays).order_by(db.stays.c.ref)))
        pins = seed.demo_pins()
        return [
            {"stay_ref": s.ref, "pin": pins.get(s.ref, ""), "property": config.PROPERTIES[s.property], "tier": s.tier,
             "check_out": s.check_out}
            for s in stays
        ]  # fmt: skip

    @app.post("/api/login", dependencies=[Depends(writes)])
    def login(body: LoginBody, request: Request, response: Response):
        stay_key = f"stay:{body.stay_ref.strip().upper()}"
        client_key = f"client:{request.client.host if request.client else '?'}"
        if throttle.locked(stay_key, client_key):
            raise HTTPException(401, "not signed in")
        try:
            token = identity.login(engine, body.stay_ref, body.pin, key, now())
        except LoginRefused:
            throttle.fail(stay_key, client_key)
            raise HTTPException(401, "not signed in") from None
        throttle.clear(stay_key)
        p = identity.verify(token, engine, key, now())
        max_age = max(int((p.expires_at - now()).total_seconds()), 1)
        response.set_cookie(COOKIE, token, max_age=max_age, path="/", httponly=True, samesite="strict", secure=secure)
        return _me(p)

    def _me(p: Principal) -> dict:
        return {
            "first_name": _first_name(engine, p.guest_id),
            "property": config.PROPERTIES[p.property],
            "tier": p.tier,
            "session_ends": p.expires_at.isoformat(timespec="minutes"),
        }

    @app.get("/api/me")
    def me(request: Request):
        """Who is signed in, or `{"signed_in": false}` (a normal state, so not an error status)."""
        try:
            return {"signed_in": True, **_me(principal(request))}
        except HTTPException:
            return {"signed_in": False}

    @app.post("/api/chat", dependencies=[Depends(writes)])
    def chat(body: ChatBody, p: Principal = Depends(principal)):
        try:
            session = store.open(p, now())
        except Expired:
            raise HTTPException(401, "your stay has ended") from None
        try:
            turn = coordinator.handle(session, body.message)
        except Exception as exc:  # noqa: BLE001 - the guest gets a safe message; the type is logged, not the text
            print(f"s18 chat error: {type(exc).__name__}", flush=True)
            return JSONResponse(
                {"reply": "Sorry, something went wrong on our side. Please try again or ask the front desk."},
                status_code=503,
            )
        return {
            "reply": turn.reply,
            "trace": {
                "parts": [{"agent": part.agent, "steps": part.steps} for part in turn.parts],
                "calls": [{"agent": c.agent, "tool": c.tool, "decision": c.reason} for c in turn.calls],
                "remembered": turn.remembered,
                "injection_flagged": turn.injection_flagged,
                "model_calls": turn.model_calls,
                "seconds": round(turn.seconds, 2),
            },
        }

    @app.get("/api/memory")
    def memory(p: Principal = Depends(principal)):
        try:
            session = store.open(p, now())
        except Expired:
            raise HTTPException(401, "your stay has ended") from None
        return {**session.snapshot(), "facts": session.facts(), "history": session.history(limit=20)}

    @app.post("/api/forget", dependencies=[Depends(writes)])
    def forget(p: Principal = Depends(principal)):
        try:
            store.open(p, now()).forget()
        except Expired:
            pass
        return {"forgotten": True}

    @app.post("/api/logout", dependencies=[Depends(writes)])
    def logout(request: Request, response: Response):
        token = request.cookies.get(COOKIE, "")
        try:
            identity.revoke(engine, identity.verify(token, engine, key, now()))
        except InvalidSession:
            pass
        clear_cookie(response)
        return {"signed_out": True}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def _lazy_app():  # pragma: no cover - the uvicorn entry point
    return create_app()


def __getattr__(name: str):  # pragma: no cover - `uvicorn guestmem.web:app` builds the app on first use
    if name == "app":
        return _lazy_app()
    raise AttributeError(name)


def main() -> None:  # pragma: no cover - starts a server
    import uvicorn

    print(f"s18 concierge on http://127.0.0.1:{config.PORT} (mode {os.getenv('S18_PROVIDER_MODE', 'scripted')})")
    uvicorn.run(_lazy_app(), host="127.0.0.1", port=config.PORT)


if __name__ == "__main__":  # pragma: no cover
    main()
