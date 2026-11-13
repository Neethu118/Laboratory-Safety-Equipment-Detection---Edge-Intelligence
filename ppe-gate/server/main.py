"""PPE gate monitoring server (FastAPI).

Devices POST batches to /api/v1/ingest/*; the dashboard reads /api/v1/* and listens on /ws.
Run with: python run_server.py   (from the project folder)
"""
import asyncio
import csv
import gzip
import hmac
import io
import json
import logging
import re
import secrets
import time
import zlib
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from server import alerts, db, hub, security, settings, stats

log = logging.getLogger("server")

DEVICE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")
ROLE_LEVEL = {"viewer": 1, "operator": 2, "admin": 3}
last_status = {}        # device_id -> last status broadcast to dashboards


# ---------- startup ----------
def bootstrap_admin():
    if db.count_users():
        return
    password = settings.ADMIN_PASSWORD
    generated = not password
    if generated:
        password = secrets.token_urlsafe(12)
    db.create_user(settings.ADMIN_USERNAME, security.hash_password(password), "admin")
    if generated:
        log.warning("FIRST START: created user %r with password %s  (shown once; change it in the dashboard)",
                    settings.ADMIN_USERNAME, password)
    else:
        log.info("first start: created user %r from PPEGATE_ADMIN_PASSWORD", settings.ADMIN_USERNAME)


async def sweep_loop():
    """Every few seconds: find devices that went silent and re-check alert rules."""
    while True:
        try:
            changes, statuses = await run_in_threadpool(alerts.sweep)
            for device_id, status in statuses.items():
                if last_status.get(device_id) != status:
                    if device_id in last_status:
                        log.info("device %s is now %s", device_id, status)
                        await hub.broadcast({"type": "device", "device_id": device_id, "status": status})
                    last_status[device_id] = status
            await broadcast_alerts(changes)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("sweep failed")
        await asyncio.sleep(settings.SWEEP_SECONDS)


async def retention_loop():
    while True:
        try:
            h, e, a = await run_in_threadpool(db.purge_old)
            if h or e or a:
                log.info("retention: removed %d health rows, %d events, %d alerts", h, e, a)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("retention failed")
        await asyncio.sleep(24 * 3600)


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(db.init)
    await run_in_threadpool(bootstrap_admin)
    tasks = [asyncio.create_task(sweep_loop()), asyncio.create_task(retention_loop())]
    log.info("server ready (database: %s)", settings.DB_URL.split("@")[-1])
    yield
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="PPE gate monitor", version="1.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
if settings.CORS_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def access_log(request: Request, call_next):
    t0 = time.time()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)
    ms = (time.time() - t0) * 1000
    level = logging.WARNING if response.status_code >= 500 else logging.DEBUG
    log.log(level, "%s %s -> %d (%.0f ms)", request.method, request.url.path, response.status_code, ms)
    return response


# ---------- helpers ----------
def alerts_json(rows):
    return [alerts.to_json(a) for a in rows]


async def broadcast_alerts(changes):
    for action, alert in changes:
        await hub.broadcast({"type": "alert", "action": action, "alert": alerts.to_json(alert)})


def event_json(r):
    out = {k: r[k] for k in ("device_id", "uid", "occurred", "received", "kind", "session", "check_seconds", "issues")}
    out["id"] = r.get("id")
    out["data"] = json.loads(r["data"]) if isinstance(r["data"], str) else r["data"]
    return out


KIND_LABEL = {"check_started": "Check started", "access_granted": "Check passed", "check_abandoned": "Check abandoned"}


def csv_cell(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s      # stop spreadsheets running device-supplied text as formulas


# ---------- authentication ----------
def current_user(authorization: str | None = Header(None)):
    username = security.read_token(authorization[7:]) if authorization and authorization.startswith("Bearer ") else None
    user = db.get_user(username) if username else None
    if not user or not user["enabled"]:
        raise HTTPException(401, "Sign in again")
    return user


def require(role):
    def dep(user=Depends(current_user)):
        if ROLE_LEVEL[user["role"]] < ROLE_LEVEL[role]:
            raise HTTPException(403, "Your role cannot do this")
        return user
    return dep


def device_auth(request: Request, x_device_id: str = Header(""), x_api_key: str = Header("")):
    row = db.get_device(x_device_id) if DEVICE_ID_RE.match(x_device_id) else None
    stored = row["key_hash"] if row else ""
    match = hmac.compare_digest(db.hash_key(x_api_key), stored)
    if not (match and row and row["enabled"]):
        log.warning("rejected device credentials for %r from %s", x_device_id[:32],
                    request.client.host if request.client else "?")
        raise HTTPException(401, "Bad device credentials")
    return row


class LoginBody(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


class PasswordBody(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(min_length=settings.MIN_PASSWORD_LENGTH, max_length=200)


@app.post("/api/v1/auth/login")
def login(body: LoginBody, request: Request):
    client = request.client.host if request.client else "?"
    wait = security.locked_for(client, body.username)
    if wait:
        raise HTTPException(429, f"Too many failed attempts. Try again in {wait} s.")
    user = db.get_user(body.username)
    if not (security.check_login(user, body.password) and user["enabled"]):
        n = security.record_failure(client, body.username)
        log.warning("failed sign-in for %r from %s (failure %d)", body.username[:64], client, n)
        raise HTTPException(401, "Wrong username or password")
    security.record_success(client, body.username)
    log.info("signed in: %s", user["username"])
    return {"token": security.make_token(user["username"]), "expires_in": settings.TOKEN_HOURS * 3600,
            "user": {"username": user["username"], "role": user["role"]}}


@app.get("/api/v1/auth/me")
def me(user=Depends(current_user)):
    return {"username": user["username"], "role": user["role"]}


@app.post("/api/v1/auth/password")
def change_password(body: PasswordBody, user=Depends(current_user)):
    if not security.verify_password(body.current, user["password_hash"]):
        raise HTTPException(400, "The current password is wrong")
    db.update_user(user["username"], password_hash=security.hash_password(body.new))
    log.info("password changed: %s", user["username"])
    return {"ok": True}


# ---------- users (admin) ----------
class NewUser(BaseModel):
    username: str
    password: str = Field(min_length=settings.MIN_PASSWORD_LENGTH, max_length=200)
    role: Literal["viewer", "operator", "admin"]


class UserPatch(BaseModel):
    role: Literal["viewer", "operator", "admin"] | None = None
    enabled: bool | None = None
    password: str | None = Field(None, min_length=settings.MIN_PASSWORD_LENGTH, max_length=200)


@app.get("/api/v1/users")
def users_list(_=Depends(require("admin"))):
    return db.list_users()


@app.post("/api/v1/users", status_code=201)
def users_create(body: NewUser, admin=Depends(require("admin"))):
    if not USERNAME_RE.match(body.username):
        raise HTTPException(422, "Username: 3-64 letters, digits, dot, dash or underscore")
    if db.get_user(body.username):
        raise HTTPException(409, "That username is taken")
    db.create_user(body.username, security.hash_password(body.password), body.role)
    log.info("user created: %s (%s) by %s", body.username, body.role, admin["username"])
    return {"username": body.username, "role": body.role}


@app.patch("/api/v1/users/{username}")
def users_patch(username: str, body: UserPatch, admin=Depends(require("admin"))):
    target = db.get_user(username)
    if not target:
        raise HTTPException(404, "Unknown user")
    if target["username"] == admin["username"] and (body.enabled is False or (body.role and body.role != "admin")):
        raise HTTPException(400, "You cannot disable or demote your own account")
    fields = {}
    if body.role:
        fields["role"] = body.role
    if body.enabled is not None:
        fields["enabled"] = body.enabled
    if body.password:
        fields["password_hash"] = security.hash_password(body.password)
    if fields:
        db.update_user(target["username"], **fields)
        log.info("user updated: %s %s by %s", target["username"], sorted(f for f in fields if f != "password_hash") +
                 (["password"] if body.password else []), admin["username"])
    return {"ok": True}


# ---------- ingest (devices) ----------
class Item(BaseModel):
    uid: str = Field(min_length=1, max_length=64)
    ts: float = Field(allow_inf_nan=False)
    kind: str = Field(min_length=1, max_length=32)
    data: dict = Field(default_factory=dict)


class Batch(BaseModel):
    items: list[Item] = Field(max_length=settings.MAX_ITEMS)


async def read_body(request):
    """Raw body, gunzipped if the device compressed it, with size limits both before and after."""
    try:
        if int(request.headers.get("content-length", 0)) > settings.MAX_BODY:
            raise HTTPException(413, "Body too large")
    except ValueError:
        raise HTTPException(400, "Bad Content-Length")
    raw = await request.body()
    if request.headers.get("content-encoding", "").lower() == "gzip":
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            raw = d.decompress(raw, settings.MAX_BODY)
        except zlib.error:
            raise HTTPException(400, "Bad gzip data")
        if d.unconsumed_tail:
            raise HTTPException(413, "Body too large")
    return raw


async def ingest(request, device, table):
    try:
        batch = Batch.model_validate_json(await read_body(request))
    except ValidationError:
        raise HTTPException(422, "Bad payload")
    now = time.time()
    device_id = device["device_id"]
    items = [i.model_dump() for i in batch.items]
    if table == "events":
        items = [i for i in items if i["kind"] != "door_relocked"]     # older edge versions sent this; there is no door to report
    store = db.store_events if table == "events" else db.store_health
    new = await run_in_threadpool(store, device_id, items, now)

    info = None
    if table == "health":
        startups = [i for i in items if i["kind"] == "startup"]
        info = startups[-1]["data"] if startups else None
        if any(i["kind"] == "shutdown" for i in items):
            log.info("device %s reported shutdown", device_id)
    await run_in_threadpool(db.touch_device, device_id, now, info)
    if info:
        log.info("device %s started: %s", device_id, json.dumps(info)[:300])

    if new and table == "events":
        changes = await run_in_threadpool(alerts.on_events, device_id, new)
        await hub.broadcast({"type": "events", "items": [event_json(r) for r in new[-20:]]})
    else:
        changes = await run_in_threadpool(alerts.evaluate_device, db.get_device(device_id))
    beats = [r for r in new if r["kind"] == "heartbeat"] if table == "health" else []
    if beats:
        last = max(beats, key=lambda r: r["occurred"])
        await hub.broadcast({"type": "health", "device_id": device_id, "occurred": last["occurred"],
                             "data": json.loads(last["data"])})
    if last_status.get(device_id) != "online":
        if device_id in last_status:
            log.info("device %s is online again", device_id)
        last_status[device_id] = "online"
        await hub.broadcast({"type": "device", "device_id": device_id, "status": "online"})
    await broadcast_alerts(changes)
    return {"accepted": len(items), "new": len(new), "server_time": now}


@app.post("/api/v1/ingest/events")
async def ingest_events(request: Request, device=Depends(device_auth)):
    return await ingest(request, device, "events")


@app.post("/api/v1/ingest/health")
async def ingest_health(request: Request, device=Depends(device_auth)):
    return await ingest(request, device, "health")


# ---------- devices ----------
class NewDevice(BaseModel):
    device_id: str


def device_json(row, now, counts):
    hb = db.latest_heartbeat(row["device_id"])
    return {
        "device_id": row["device_id"], "status": db.device_status(row, now), "enabled": row["enabled"],
        "created": row["created"], "last_seen": row["last_seen"],
        "last_seen_age_s": None if row["last_seen"] is None else round(now - row["last_seen"]),
        "info": json.loads(row["info"]) if row["info"] else None,
        "health": None if not hb else {"occurred": hb["occurred"], "age_s": round(now - hb["received"]), **hb["data"]},
        "open_alerts": counts.get(row["device_id"], 0),
    }


@app.get("/api/v1/devices")
def devices_list(_=Depends(current_user)):
    now, counts = time.time(), db.active_alert_counts()
    return {"now": now, "devices": [device_json(r, now, counts) for r in db.list_devices()]}


@app.post("/api/v1/devices", status_code=201)
def devices_create(body: NewDevice, admin=Depends(require("admin"))):
    if not DEVICE_ID_RE.match(body.device_id):
        raise HTTPException(422, "Device ID: 2-32 characters, lowercase letters, digits, - or _")
    key = db.create_device(body.device_id)
    if key is None:
        raise HTTPException(409, "That device already exists")
    log.info("device created: %s by %s", body.device_id, admin["username"])
    return {"device_id": body.device_id, "api_key": key, "note": "The key is shown once. Put it in the device's device_config.py."}


@app.post("/api/v1/devices/{device_id}/rotate-key")
def devices_rotate(device_id: str, admin=Depends(require("admin"))):
    key = db.rotate_device_key(device_id)
    if key is None:
        raise HTTPException(404, "Unknown device")
    log.info("device key rotated: %s by %s", device_id, admin["username"])
    return {"device_id": device_id, "api_key": key, "note": "The old key no longer works."}


@app.post("/api/v1/devices/{device_id}/{action}")
def devices_toggle(device_id: str, action: Literal["enable", "disable"], admin=Depends(require("admin"))):
    if not db.set_device_enabled(device_id, action == "enable"):
        raise HTTPException(404, "Unknown device")
    log.info("device %sd: %s by %s", action, device_id, admin["username"])
    return {"device_id": device_id, "enabled": action == "enable"}


# ---------- data ----------
@app.get("/api/v1/events")
def events_list(device_id: str | None = None, kind: str | None = None, issue: str | None = None,
                since: float | None = None, until: float | None = None, session: str | None = None,
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), _=Depends(current_user)):
    total, rows = db.query_events(limit, offset, device_id=device_id, kind=kind, issue=issue,
                                  since=since, until=until, session=session)
    return {"total": total, "items": [event_json(r) for r in rows]}


@app.get("/api/v1/events/export.csv")
def events_export(device_id: str | None = None, kind: str | None = None, issue: str | None = None,
                  since: float | None = None, until: float | None = None, _=Depends(current_user)):
    def rows():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["time_utc", "device", "event", "session", "check_seconds", "issues", "details"])
        yield buf.getvalue()
        for r in db.iter_events(settings.MAX_EXPORT_ROWS, device_id=device_id, kind=kind, issue=issue,
                                since=since, until=until):
            buf.seek(0), buf.truncate()
            w.writerow([csv_cell(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(r["occurred"]))), csv_cell(r["device_id"]),
                        csv_cell(KIND_LABEL.get(r["kind"], r["kind"])), csv_cell(r["session"]), csv_cell(r["check_seconds"]),
                        csv_cell(r["issues"].strip(",")), csv_cell(json.dumps(r["data"]))])
            yield buf.getvalue()
    return StreamingResponse(rows(), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="gate-events.csv"'})


@app.get("/api/v1/stats")
def stats_get(hours: int = Query(24, ge=1, le=720), device_id: str | None = None,
              tz: int = Query(0, ge=-840, le=840), _=Depends(current_user)):
    return stats.compute(hours, device_id, tz)


@app.get("/api/v1/health/series")
def health_series(hours: int = Query(24, ge=1, le=168), device_id: str | None = None, _=Depends(current_user)):
    return stats.series(hours, device_id)


# ---------- alerts ----------
@app.get("/api/v1/alerts")
def alerts_get(status: Literal["active", "open", "acknowledged", "resolved", "all"] = "active",
               device_id: str | None = None, limit: int = Query(100, ge=1, le=500), _=Depends(current_user)):
    return {"items": alerts_json(db.list_alerts(status, limit, device_id))}


@app.post("/api/v1/alerts/{alert_id}/ack")
async def alert_ack(alert_id: int, user=Depends(require("operator"))):
    a = await run_in_threadpool(db.ack_alert, alert_id, user["username"])
    if not a:
        raise HTTPException(409, "That alert is not open")
    log.info("alert %d acknowledged by %s", alert_id, user["username"])
    await broadcast_alerts([("acknowledged", a)])
    return alerts.to_json(a)


@app.post("/api/v1/alerts/{alert_id}/resolve")
async def alert_resolve(alert_id: int, user=Depends(require("operator"))):
    a = await run_in_threadpool(db.get_alert, alert_id)
    if not a:
        raise HTTPException(404, "Unknown alert")
    if a["status"] != "resolved":
        a = await run_in_threadpool(db.resolve_alert, alert_id)
        log.info("alert %d resolved by %s", alert_id, user["username"])
        await broadcast_alerts([("resolved", a)])
    return alerts.to_json(a)


# ---------- live updates ----------
@app.websocket("/ws")
async def live(ws: WebSocket):
    await ws.accept()
    try:
        msg = await asyncio.wait_for(ws.receive_json(), timeout=5)
        username = security.read_token(str(msg.get("token", ""))) if msg.get("type") == "auth" else None
        user = await run_in_threadpool(db.get_user, username) if username else None
    except Exception:
        user = None
    if not user or not user["enabled"]:
        await ws.close(code=4401)
        return
    await ws.send_json({"type": "ready", "server_time": time.time()})
    hub.add(ws)
    try:
        while True:
            await ws.receive_text()          # the dashboard sends a ping now and then; nothing else is accepted
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.remove(ws)


@app.get("/healthz")
def healthz():
    return {"ok": True}


# ---------- dashboard (built React app) ----------
_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self' ws: wss:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
if (settings.WEB_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=settings.WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "ws")):
            raise HTTPException(404, "Not found")
        target = (settings.WEB_DIST / path).resolve()
        if path and target.is_file() and settings.WEB_DIST.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(settings.WEB_DIST / "index.html", headers={
            "Content-Security-Policy": _CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache"})
