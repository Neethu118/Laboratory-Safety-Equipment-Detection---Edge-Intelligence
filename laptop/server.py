"""Receiving server for one or many gate devices (standard library only). Run: python server.py

Each device has its own key. It sends X-Device-Id + X-API-Key; the server takes the device's
identity from the authenticated key, never from the payload, so one device cannot send data
as another. Keys are stored hashed, shown once when created, and can be rotated or disabled.

Device endpoints (device key):
  POST /api/events, POST /api/health          body {"items": [{uid, ts, kind, data}, ...]}

Admin endpoints (header X-Admin-Key; device keys cannot read data):
  POST /admin/devices/create|rotate|disable|enable     body {"device_id": "gate-02"}
  GET  /admin/devices                                  status of every device
  GET  /api/events?device_id=&kind=&limit=
  GET  /api/health?device_id=&kind=&limit=
  GET  /api/summary?device_id=
"""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HOST = "0.0.0.0"
PORT = 8000
ADMIN_KEY = "change-me-admin"      # admin/read access; keep it separate from the device keys
DB_PATH = "gate_server.db"
MAX_BODY = 1_000_000
MAX_ITEMS = 500
OFFLINE_AFTER = 120                # seconds without any data before a device shows as offline
TABLES = {"/api/events": "events", "/api/health": "health"}
DEVICE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")

db_lock = threading.Lock()


def run(sql, args=(), many=False):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        try:
            cur = conn.executemany(sql, args) if many else conn.execute(sql, args)
            rows = cur.fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()


def init_db():
    run("CREATE TABLE IF NOT EXISTS devices (device_id TEXT PRIMARY KEY, key_hash TEXT NOT NULL, "
        "enabled INTEGER NOT NULL DEFAULT 1, created REAL, last_seen REAL)")
    for table in TABLES.values():
        run(f"CREATE TABLE IF NOT EXISTS {table} (device_id TEXT, uid TEXT, ts REAL, received REAL, "
            "kind TEXT, data TEXT, PRIMARY KEY (device_id, uid))")
        run(f"CREATE INDEX IF NOT EXISTS idx_{table}_received ON {table} (received)")


def hash_key(key):
    # keys are long random tokens, so a plain SHA-256 is enough (no password-style stretching needed)
    return hashlib.sha256(key.encode()).hexdigest()


def store(table, device_id, items):
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise ValueError("bad items")
    now = time.time()
    rows = [(device_id, str(i["uid"]), float(i["ts"]), now, str(i["kind"]), json.dumps(i["data"]))
            for i in items]
    run(f"INSERT OR IGNORE INTO {table} (device_id, uid, ts, received, kind, data) "
        "VALUES (?, ?, ?, ?, ?, ?)", rows, many=True)
    return len(rows)


def admin_action(action, device_id):
    """Returns (http_code, response). The key is returned only by create and rotate."""
    if not DEVICE_ID_RE.match(device_id):
        return 400, {"error": "device_id must be 2-32 chars: lowercase letters, digits, - or _"}
    exists = bool(run("SELECT 1 FROM devices WHERE device_id = ?", (device_id,)))
    if action == "create":
        if exists:
            return 409, {"error": "device already exists"}
        key = secrets.token_urlsafe(32)
        run("INSERT INTO devices (device_id, key_hash, enabled, created, last_seen) "
            "VALUES (?, ?, 1, ?, NULL)", (device_id, hash_key(key), time.time()))
        return 200, {"device_id": device_id, "api_key": key, "note": "shown once; store it on the device"}
    if not exists:
        return 404, {"error": "unknown device"}
    if action == "rotate":
        key = secrets.token_urlsafe(32)
        run("UPDATE devices SET key_hash = ? WHERE device_id = ?", (hash_key(key), device_id))
        return 200, {"device_id": device_id, "api_key": key, "note": "old key no longer works"}
    if action in ("disable", "enable"):
        run("UPDATE devices SET enabled = ? WHERE device_id = ?", (int(action == "enable"), device_id))
        return 200, {"device_id": device_id, "enabled": action == "enable"}
    return 404, {"error": "unknown action"}


def list_devices(device_id=None):
    rows = run("SELECT device_id, enabled, created, last_seen FROM devices"
               + (" WHERE device_id = ?" if device_id else "") + " ORDER BY device_id",
               (device_id,) if device_id else ())
    now = time.time()
    out = []
    for d, enabled, created, seen in rows:
        if not enabled:
            status = "disabled"
        elif seen is None:
            status = "never seen"
        elif now - seen > OFFLINE_AFTER:
            status = "offline"
        else:
            status = "online"
        out.append({"device_id": d, "status": status, "created": created,
                    "last_seen_s_ago": None if seen is None else round(now - seen)})
    return out


def latest(table, limit, device_id=None, kind=None):
    conds, args = [], []
    if device_id:
        conds.append("device_id = ?")
        args.append(device_id)
    if kind:
        conds.append("kind = ?")
        args.append(kind)
    where = "WHERE " + " AND ".join(conds) if conds else ""
    rows = run(f"SELECT device_id, uid, ts, received, kind, data FROM {table} {where} "
               "ORDER BY received DESC, ts DESC LIMIT ?", (*args, limit))
    return [{"device_id": d, "uid": u, "ts": t, "received": r, "kind": k, "data": json.loads(x)}
            for d, u, t, r, k, x in rows]


def summary(device_id=None):
    out = {d["device_id"]: {**d, "event_counts": {}, "top_issues": [], "latest_health": None}
           for d in list_devices(device_id)}
    flt = " AND device_id = ?" if device_id else ""
    args = (device_id,) if device_id else ()

    for d, kind, n in run(f"SELECT device_id, kind, COUNT(*) FROM events WHERE 1=1{flt} "
                          "GROUP BY device_id, kind", args):
        if d in out:
            out[d]["event_counts"][kind] = n

    issues = {}
    rows = run("SELECT device_id, data FROM events WHERE kind IN ('access_granted', 'check_abandoned')"
               f"{flt} ORDER BY received DESC LIMIT 5000", args)
    for d, data in rows:
        c = issues.setdefault(d, Counter())
        info = json.loads(data)
        for m in info.get("missing_at_grant", []) + info.get("last_issue", []):
            c[m.rsplit(" ", 1)[0] if "/" in m.split()[-1] else m] += 1    # "goggles 0/1" -> "goggles"
    for d, c in issues.items():
        if d in out:
            out[d]["top_issues"] = c.most_common(5)

    rows = run("SELECT device_id, MAX(received), data FROM health WHERE kind = 'heartbeat'"
               f"{flt} GROUP BY device_id", args)
    for d, _, data in rows:
        if d in out:
            out[d]["latest_health"] = json.loads(data)
    return {"devices": out}


def parse_body(raw):
    try:
        body = json.loads(raw)
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def is_admin(self):
        return hmac.compare_digest(self.headers.get("X-Admin-Key", "").encode(), ADMIN_KEY.encode())

    def device_from_key(self):
        """Returns the authenticated device_id, or None. Unknown ids and wrong keys take the same path."""
        device_id = self.headers.get("X-Device-Id", "")
        rows = run("SELECT key_hash, enabled FROM devices WHERE device_id = ?", (device_id,))
        stored, enabled = rows[0] if rows else ("", 0)
        match = hmac.compare_digest(hash_key(self.headers.get("X-API-Key", "")), stored)
        return device_id if (match and enabled) else None

    def read_body(self):
        """Returns the raw body, or None after sending an error reply."""
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self.reply(413 if length > MAX_BODY else 400, {"error": "bad length"})
            return None
        return self.rfile.read(length)

    def do_POST(self):
        raw = self.read_body()
        if raw is None:
            return
        path = urlparse(self.path).path

        if path in TABLES:
            device_id = self.device_from_key()
            if device_id is None:
                return self.reply(401, {"error": "bad device credentials"})
            body = parse_body(raw)
            if body is None:
                return self.reply(400, {"error": "bad payload"})
            try:
                accepted = store(TABLES[path], device_id, body["items"])
            except (ValueError, KeyError, TypeError):
                return self.reply(400, {"error": "bad payload"})
            run("UPDATE devices SET last_seen = ? WHERE device_id = ?", (time.time(), device_id))
            return self.reply(200, {"accepted": accepted})

        if path.startswith("/admin/devices/"):
            if not self.is_admin():
                return self.reply(401, {"error": "bad admin key"})
            body = parse_body(raw)
            if body is None:
                return self.reply(400, {"error": "bad payload"})
            code, obj = admin_action(path.rsplit("/", 1)[1], str(body.get("device_id", "")))
            return self.reply(code, obj)

        self.reply(404, {"error": "not found"})

    def do_GET(self):
        if not self.is_admin():
            return self.reply(401, {"error": "bad admin key"})
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            limit = min(max(int(q.get("limit", 50)), 1), 500)
        except ValueError:
            return self.reply(400, {"error": "bad limit"})
        if url.path in TABLES:
            return self.reply(200, latest(TABLES[url.path], limit, q.get("device_id"), q.get("kind")))
        if url.path == "/api/summary":
            return self.reply(200, summary(q.get("device_id")))
        if url.path == "/admin/devices":
            return self.reply(200, list_devices())
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    init_db()
    if ADMIN_KEY == "change-me-admin":
        print("WARNING: ADMIN_KEY is still the default. Change it before exposing this server.")
    print(f"listening on {HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
