"""Store-and-forward uplink to the server.

Items are queued in a local SQLite file and sent in gzip-compressed batches by a background thread,
so the gate never waits on the network. If the server is down, items stay queued and are retried
with backoff (and survive a restart of the program). Per-device settings are in device_config.py.
"""
import gzip
import json
import logging
import os
import random
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import uuid

try:
    from device_config import SERVER_URL, DEVICE_ID, API_KEY
except ImportError:
    raise SystemExit("uplink: create device_config.py next to this file (SERVER_URL, DEVICE_ID, API_KEY)")

log = logging.getLogger("uplink")

QUEUE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uplink_queue.db")
SEND_INTERVAL = 2.0        # seconds between send attempts
MAX_BACKOFF = 60.0         # retry delay ceiling while the server is unreachable
BATCH_SIZE = 50
TIMEOUT = 5                # seconds to wait for the server; the gate never waits on this
COMPRESS_OVER = 512        # gzip bodies larger than this many bytes
ENDPOINTS = {"events": "/api/v1/ingest/events", "health": "/api/v1/ingest/health"}
MAX_QUEUED = {"events": 20000, "health": 500}    # oldest items are dropped beyond this
CLOCK_WARN_SECONDS = 5

_lock = threading.Lock()
_stop = threading.Event()
_db = None
_thread = None
_net = {"ok_at": None, "failures": 0, "skew": None}
_warned = {}


def _warn_every(key, seconds, level, msg, *args):
    """Log at most once per `seconds` for the same key, so a long outage does not flood the log."""
    if time.time() - _warned.get(key, 0) >= seconds:
        _warned[key] = time.time()
        log.log(level, msg, *args)


def start():
    global _db, _thread
    _db = sqlite3.connect(QUEUE_PATH, check_same_thread=False)
    _db.execute("CREATE TABLE IF NOT EXISTS queue ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT, uid TEXT, "
                "ts REAL, kind TEXT, data TEXT)")
    _db.commit()
    waiting = backlog()
    log.info("uplink started: device %s -> %s (%s waiting from an earlier run)", DEVICE_ID, SERVER_URL,
             waiting or "nothing")
    _stop.clear()
    _thread = threading.Thread(target=_sender_loop, name="uplink", daemon=True)
    _thread.start()


def stop():
    """Stop the sender after one last send attempt."""
    _stop.set()
    if _thread:
        _thread.join(timeout=TIMEOUT * 3)
    log.info("uplink stopped (%s still queued)", backlog() or "nothing")


def put(channel, kind, data):
    """Queue one item. Never raises and never touches the network."""
    if _db is None:
        return
    try:
        with _lock:
            _db.execute("INSERT INTO queue (channel, uid, ts, kind, data) VALUES (?, ?, ?, ?, ?)",
                        (channel, uuid.uuid4().hex, time.time(), kind, json.dumps(data)))
            dropped = _db.execute("DELETE FROM queue WHERE id IN (SELECT id FROM queue WHERE channel = ? "
                                  "ORDER BY id DESC LIMIT -1 OFFSET ?)", (channel, MAX_QUEUED[channel])).rowcount
            _db.commit()
        if dropped:
            _warn_every("full-" + channel, 60, logging.WARNING,
                        "local %s queue is full: dropped the %d oldest item(s)", channel, dropped)
    except Exception:
        log.exception("could not queue a %s item", kind)


def backlog():
    """Number of items waiting to be sent, per channel."""
    if _db is None:
        return {}
    with _lock:
        return dict(_db.execute("SELECT channel, COUNT(*) FROM queue GROUP BY channel").fetchall())


def status():
    """Network state for the heartbeat."""
    ok = _net["ok_at"]
    return {"queue_backlog": backlog(),
            "last_send_ok_age_s": None if ok is None else round(time.time() - ok, 1),
            "send_failures": _net["failures"],
            "clock_skew_s": _net["skew"]}


def _failed(reason, level=logging.WARNING):
    _net["failures"] += 1
    if _net["failures"] == 1:
        log.log(level, "cannot reach the server (%s); data is kept locally and will be retried", reason)
    else:
        log.debug("send failed again (%d in a row): %s", _net["failures"], reason)
    return -1


def _send_channel(channel):
    """Send one batch. Returns the number delivered or dropped, or -1 if it should be retried later."""
    with _lock:
        rows = _db.execute("SELECT id, uid, ts, kind, data FROM queue WHERE channel = ? "
                           "ORDER BY id LIMIT ?", (channel, BATCH_SIZE)).fetchall()
    if not rows:
        return 0
    items = [{"uid": uid, "ts": ts, "kind": kind, "data": json.loads(data)} for _, uid, ts, kind, data in rows]
    body = json.dumps({"items": items}).encode()
    headers = {"Content-Type": "application/json", "X-Device-Id": DEVICE_ID, "X-API-Key": API_KEY}
    if len(body) > COMPRESS_OVER:
        body = gzip.compress(body, 5)
        headers["Content-Encoding"] = "gzip"
    req = urllib.request.Request(SERVER_URL + ENDPOINTS[channel], data=body, method="POST", headers=headers)
    sent_at = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            reply = json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            _warn_every("auth", 60, logging.ERROR,
                        "the server rejected this device's credentials (check DEVICE_ID and API_KEY in "
                        "device_config.py; the key may have been rotated or the device disabled). Data stays queued.")
            return _failed(f"HTTP {e.code}", logging.DEBUG)
        if e.code in (400, 413, 422):
            log.error("the server rejected a batch of %d %s item(s) as invalid (HTTP %d): dropping it",
                      len(rows), channel, e.code)
        else:
            return _failed(f"HTTP {e.code}")
    except (urllib.error.URLError, OSError, ValueError) as e:
        return _failed(getattr(e, "reason", e))
    else:
        if _net["failures"]:
            log.info("server reachable again after %d failed attempt(s)", _net["failures"])
        _net["failures"] = 0
        _net["ok_at"] = time.time()
        if isinstance(reply.get("server_time"), (int, float)):
            # device clock minus server clock, taking the middle of the request as the moment of comparison
            _net["skew"] = round((sent_at + time.time()) / 2 - reply["server_time"], 1)
            if abs(_net["skew"]) > CLOCK_WARN_SECONDS:
                _warn_every("clock", 300, logging.WARNING,
                            "this device's clock differs from the server's by %.1f s", _net["skew"])
        log.debug("sent %d %s item(s)", len(rows), channel)
    ids = [r[0] for r in rows]
    with _lock:
        _db.execute(f"DELETE FROM queue WHERE id IN ({','.join('?' * len(ids))})", ids)
        _db.commit()
    return len(rows)


def _flush():
    """Send everything queued. Returns False if the server could not be reached."""
    for channel in ENDPOINTS:
        while not _stop.is_set():
            sent = _send_channel(channel)
            if sent < 0:
                return False
            if sent < BATCH_SIZE:
                break
    return True


def _sender_loop():
    delay = SEND_INTERVAL
    while not _stop.wait(delay):
        try:
            ok = _flush()
        except Exception:
            log.exception("unexpected error while sending")
            ok = False
        # random jitter keeps many devices from retrying in step after an outage
        delay = SEND_INTERVAL if ok else min(delay * 2, MAX_BACKOFF) * random.uniform(0.8, 1.2)
    for channel in ENDPOINTS:        # last attempt on shutdown
        try:
            _send_channel(channel)
        except Exception:
            log.exception("final send failed")
