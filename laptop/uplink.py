"""Generic store-and-forward uplink.

Items are queued in a local SQLite file and sent in batches by a background thread,
so the gate never waits on the network. If the server is down, items stay queued
and are retried with backoff (and survive a restart of the program).

Per-device settings (server address, device ID, key) live in device_config.py.
"""
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import uuid

try:
    from device_config import SERVER_URL, DEVICE_ID, API_KEY
except ImportError:
    raise SystemExit("uplink: create device_config.py next to this file "
                     "(SERVER_URL, DEVICE_ID, API_KEY)")

QUEUE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uplink_queue.db")
SEND_INTERVAL = 2.0      # seconds between send attempts
MAX_BACKOFF = 60.0       # retry delay ceiling while the server is unreachable
BATCH_SIZE = 50
TIMEOUT = 5
ENDPOINTS = {"events": "/api/events", "health": "/api/health"}
MAX_QUEUED = {"events": 20000, "health": 500}    # oldest items are dropped beyond this

_lock = threading.Lock()
_stop = threading.Event()
_db = None
_thread = None
_last_warn = 0.0


def start():
    global _db, _thread
    _db = sqlite3.connect(QUEUE_PATH, check_same_thread=False)
    _db.execute("CREATE TABLE IF NOT EXISTS queue ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT, uid TEXT, "
                "ts REAL, kind TEXT, data TEXT)")
    _db.commit()
    _stop.clear()
    _thread = threading.Thread(target=_sender_loop, daemon=True)
    _thread.start()


def stop():
    """Stop the sender after one last send attempt."""
    _stop.set()
    if _thread:
        _thread.join(timeout=TIMEOUT * 3)


def put(channel, kind, data):
    """Queue one item. Never raises and never touches the network."""
    if _db is None:
        return
    try:
        with _lock:
            _db.execute("INSERT INTO queue (channel, uid, ts, kind, data) VALUES (?, ?, ?, ?, ?)",
                        (channel, uuid.uuid4().hex, time.time(), kind, json.dumps(data)))
            _db.execute("DELETE FROM queue WHERE id IN (SELECT id FROM queue WHERE channel = ? "
                        "ORDER BY id DESC LIMIT -1 OFFSET ?)", (channel, MAX_QUEUED[channel]))
            _db.commit()
    except Exception as e:
        print("uplink: could not queue item:", e)


def backlog():
    """Number of items waiting to be sent, per channel."""
    if _db is None:
        return {}
    with _lock:
        return dict(_db.execute("SELECT channel, COUNT(*) FROM queue GROUP BY channel").fetchall())


def _warn(msg):
    """Print at most once a minute, so a bad key is visible without flooding the console."""
    global _last_warn
    if time.time() - _last_warn > 60:
        print("uplink:", msg)
        _last_warn = time.time()


def _send_channel(channel):
    """Send one batch. Returns the number delivered, or -1 if it should be retried later."""
    with _lock:
        rows = _db.execute("SELECT id, uid, ts, kind, data FROM queue WHERE channel = ? "
                           "ORDER BY id LIMIT ?", (channel, BATCH_SIZE)).fetchall()
    if not rows:
        return 0
    items = [{"uid": uid, "ts": ts, "kind": kind, "data": json.loads(data)}
             for _, uid, ts, kind, data in rows]
    body = json.dumps({"items": items}).encode()
    req = urllib.request.Request(
        SERVER_URL + ENDPOINTS[channel], data=body, method="POST",
        headers={"Content-Type": "application/json", "X-Device-Id": DEVICE_ID, "X-API-Key": API_KEY})
    try:
        urllib.request.urlopen(req, timeout=TIMEOUT).close()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            _warn("server rejected this device's credentials (check DEVICE_ID and API_KEY in "
                  "device_config.py; the key may have been rotated or the device disabled). "
                  "Items stay queued.")
            return -1
        if e.code != 400:            # 5xx, ...: keep the items and retry later
            return -1
        print("uplink: server rejected a batch as malformed, dropping it")
    except (urllib.error.URLError, OSError):
        return -1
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
        except Exception as e:
            print("uplink: send error:", e)
            ok = False
        delay = SEND_INTERVAL if ok else min(delay * 2, MAX_BACKOFF)
    for channel in ENDPOINTS:        # last attempt on shutdown
        try:
            _send_channel(channel)
        except Exception:
            pass
