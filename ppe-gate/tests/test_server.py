import gzip
import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from server import alerts, db
from server.main import app

ADMIN = ("admin", "admin-password-for-tests")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def sign_in(client, user, password):
    r = client.post("/api/v1/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


@pytest.fixture(scope="module")
def admin(client):
    return sign_in(client, *ADMIN)


def new_device(client, admin, name=None):
    name = name or "t-" + uuid.uuid4().hex[:8]
    r = client.post("/api/v1/devices", json={"device_id": name}, headers=admin)
    assert r.status_code == 201, r.text
    return name, {"X-Device-Id": name, "X-API-Key": r.json()["api_key"]}


def item(kind, data=None, ts=None):
    return {"uid": uuid.uuid4().hex, "ts": ts or time.time(), "kind": kind, "data": data or {}}


def send(client, dev, path, items, gz=False):
    body = json.dumps({"items": items}).encode()
    headers = dict(dev, **{"Content-Type": "application/json"})
    if gz:
        body = gzip.compress(body)
        headers["Content-Encoding"] = "gzip"
    return client.post(f"/api/v1/ingest/{path}", content=body, headers=headers)


def active_rules(client, admin, device):
    items = client.get("/api/v1/alerts", params={"status": "active", "device_id": device}, headers=admin).json()["items"]
    return {a["rule"] for a in items}


# ---------- sign-in and roles ----------
def test_login_and_me(client, admin):
    assert client.get("/api/v1/auth/me", headers=admin).json() == {"username": "admin", "role": "admin"}
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_wrong_password_then_lockout(client):
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json={"username": "ghost", "password": "x"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "ghost", "password": "x"}).status_code == 429


def test_roles(client, admin):
    for name, role in (("viewer1", "viewer"), ("operator1", "operator")):
        r = client.post("/api/v1/users", json={"username": name, "password": "long-enough-pass", "role": role}, headers=admin)
        assert r.status_code == 201
    viewer = sign_in(client, "viewer1", "long-enough-pass")
    assert client.get("/api/v1/devices", headers=viewer).status_code == 200
    assert client.post("/api/v1/devices", json={"device_id": "nope-1"}, headers=viewer).status_code == 403
    assert client.get("/api/v1/users", headers=viewer).status_code == 403
    assert client.post("/api/v1/users", json={"username": "viewer1", "password": "long-enough-pass", "role": "viewer"},
                       headers=admin).status_code == 409
    assert client.post("/api/v1/users", json={"username": "short", "password": "tiny", "role": "viewer"},
                       headers=admin).status_code == 422
    # an admin cannot lock themselves out
    assert client.patch("/api/v1/users/admin", json={"enabled": False}, headers=admin).status_code == 400
    # a disabled user is signed out immediately
    assert client.patch("/api/v1/users/viewer1", json={"enabled": False}, headers=admin).status_code == 200
    assert client.get("/api/v1/devices", headers=viewer).status_code == 401


# ---------- ingest ----------
def test_ingest_rejects_bad_credentials(client, admin):
    dev, headers = new_device(client, admin)
    body = {"items": [item("check_started")]}
    assert client.post("/api/v1/ingest/events", json=body).status_code == 401
    assert client.post("/api/v1/ingest/events", json=body, headers={**headers, "X-API-Key": "wrong"}).status_code == 401
    assert client.post("/api/v1/ingest/events", json=body, headers={"X-Device-Id": "ghost", "X-API-Key": "x"}).status_code == 401
    assert client.post("/api/v1/ingest/events", json=body, headers={"Authorization": admin["Authorization"]}).status_code == 401
    assert client.post("/api/v1/ingest/events", json=body, headers=headers).status_code == 200


def test_ingest_gzip_dedupe_and_bad_payload(client, admin):
    dev, headers = new_device(client, admin)
    one = item("check_started", {"session": "s1", "people_in_view": 1})
    assert send(client, headers, "events", [one], gz=True).json()["new"] == 1
    r = send(client, headers, "events", [one, one])            # re-sent after a lost reply
    assert r.status_code == 200 and r.json()["new"] == 0
    assert client.get("/api/v1/events", params={"device_id": dev}, headers=admin).json()["total"] == 1
    assert send(client, headers, "events", [{"uid": "", "ts": 1, "kind": "x"}]).status_code == 422
    assert client.post("/api/v1/ingest/events", content=b"not json", headers=headers).status_code == 422
    assert client.post("/api/v1/ingest/events", content=b"not gzip", headers={**headers, "Content-Encoding": "gzip"}).status_code == 400
    bomb = gzip.compress(b"0" * 6_000_000)
    assert client.post("/api/v1/ingest/events", content=bomb, headers={**headers, "Content-Encoding": "gzip"}).status_code == 413


def test_device_cannot_send_as_another_device(client, admin):
    a, ha = new_device(client, admin)
    b, _ = new_device(client, admin)
    body = {"device_id": b, "items": [item("check_started")]}
    assert client.post("/api/v1/ingest/events", json=body, headers=ha).status_code == 200
    assert client.get("/api/v1/events", params={"device_id": a}, headers=admin).json()["total"] == 1
    assert client.get("/api/v1/events", params={"device_id": b}, headers=admin).json()["total"] == 0


def test_wrong_device_clock_is_corrected(client, admin):
    dev, headers = new_device(client, admin)
    send(client, headers, "events", [item("check_started", ts=time.time() + 10 * 86400)])
    got = client.get("/api/v1/events", params={"device_id": dev}, headers=admin).json()["items"][0]
    assert got["occurred"] <= time.time() + 1


def test_key_rotation_and_disable(client, admin):
    dev, headers = new_device(client, admin)
    new_key = client.post(f"/api/v1/devices/{dev}/rotate-key", headers=admin).json()["api_key"]
    assert send(client, headers, "health", [item("heartbeat")]).status_code == 401
    headers = {"X-Device-Id": dev, "X-API-Key": new_key}
    assert send(client, headers, "health", [item("heartbeat")]).status_code == 200
    client.post(f"/api/v1/devices/{dev}/disable", headers=admin)
    assert send(client, headers, "health", [item("heartbeat")]).status_code == 401
    client.post(f"/api/v1/devices/{dev}/enable", headers=admin)
    assert send(client, headers, "health", [item("heartbeat")]).status_code == 200


def test_device_list_shows_health_and_startup_info(client, admin):
    dev, headers = new_device(client, admin)
    send(client, headers, "health", [item("startup", {"model": "best.pt", "n": 5}),
                                     item("heartbeat", {"proc_fps": 24.5, "cpu_percent": 12})])
    row = next(d for d in client.get("/api/v1/devices", headers=admin).json()["devices"] if d["device_id"] == dev)
    assert row["status"] == "online"
    assert row["info"]["model"] == "best.pt"
    assert row["health"]["proc_fps"] == 24.5


# ---------- alerts ----------
def test_condition_alert_opens_and_resolves(client, admin):
    dev, headers = new_device(client, admin)
    send(client, headers, "health", [item("heartbeat", {"cpu_percent": 99, "disk_free_gb": 0.5, "proc_fps": 20})])
    assert {"cpu", "disk"} <= active_rules(client, admin, dev)
    send(client, headers, "health", [item("heartbeat", {"cpu_percent": 20, "disk_free_gb": 50, "proc_fps": 20})])
    assert active_rules(client, admin, dev) == set()


def test_stalled_detection_and_camera_alerts(client, admin):
    dev, headers = new_device(client, admin)
    send(client, headers, "health", [item("heartbeat", {"last_inference_age_s": 120, "pipeline": "running"})])
    assert "stalled" in active_rules(client, admin, dev)
    send(client, headers, "health", [item("heartbeat", {"last_inference_age_s": 1, "pipeline": "camera_lost"})])
    assert "camera" in active_rules(client, admin, dev)


def test_offline_alert_from_sweep_and_recovery(client, admin):
    dev, headers = new_device(client, admin)
    send(client, headers, "health", [item("heartbeat", {"proc_fps": 20})])
    db.touch_device(dev, time.time() - 600)
    changes, statuses = alerts.sweep()
    assert statuses[dev] == "offline"
    assert "offline" in active_rules(client, admin, dev)
    send(client, headers, "health", [item("heartbeat", {"proc_fps": 20})])
    assert "offline" not in active_rules(client, admin, dev)


def test_entry_granted_with_missing_item_raises_alert_and_can_be_acknowledged(client, admin):
    dev, headers = new_device(client, admin)
    send(client, headers, "events", [item("access_granted", {"session": "abc", "check_seconds": 1.6, "missing_at_grant": ["goggles 0/1"]})])
    items = client.get("/api/v1/alerts", params={"device_id": dev}, headers=admin).json()["items"]
    assert len(items) == 1 and "goggles" in items[0]["message"] and items[0]["status"] == "open"
    aid = items[0]["id"]
    viewer = sign_in(client, "operator1", "long-enough-pass")
    assert client.post(f"/api/v1/alerts/{aid}/ack", headers=viewer).status_code == 200
    assert client.post(f"/api/v1/alerts/{aid}/ack", headers=viewer).status_code == 409     # already acknowledged
    assert client.post(f"/api/v1/alerts/{aid}/resolve", headers=viewer).json()["status"] == "resolved"


def test_abandon_burst_alert(client, admin):
    dev, headers = new_device(client, admin)
    send(client, headers, "health", [item("heartbeat", {"proc_fps": 20})])
    send(client, headers, "events", [item("check_abandoned", {"session": f"s{i}", "last_issue": ["one person at a time"]}) for i in range(5)])
    assert "abandon_burst" in active_rules(client, admin, dev)


# ---------- statistics, history, export ----------
def seed_checks(client, dev, headers):
    send(client, headers, "events", [
        item("access_granted", {"session": "g1", "check_seconds": 1.0}),
        item("access_granted", {"session": "g2", "check_seconds": 2.0}),
        item("access_granted", {"session": "g3", "check_seconds": 3.0, "missing_at_grant": ["goggles 0/1"]}),
        item("check_abandoned", {"session": "a1", "check_seconds": 4.0, "last_issue": ["one person at a time"]}),
        item("check_abandoned", {"session": "a2", "check_seconds": 4.0, "last_issue": ["gloves 1/2", "shoes 0/2"]}),
    ])


def test_stats(client, admin):
    dev, headers = new_device(client, admin)
    seed_checks(client, dev, headers)
    s = client.get("/api/v1/stats", params={"hours": 1, "device_id": dev, "tz": 330}, headers=admin).json()
    assert s["totals"] == {"checks": 5, "granted": 3, "abandoned": 2, "abandon_rate": 0.4, "granted_with_missing": 1}
    assert s["check_seconds"]["median"] == 2.0
    assert dict(s["issues"]["abandoned"]) == {"one person at a time": 1, "gloves": 1, "shoes": 1}
    assert dict(s["issues"]["granted_with_missing"]) == {"goggles": 1}
    assert sum(b[1] for b in s["buckets"]) == 3 and sum(b[2] for b in s["buckets"]) == 2
    assert all((b[0] + 330 * 60) % s["bucket_s"] == 0 for b in s["buckets"])      # buckets follow local clock time


def test_health_series(client, admin):
    dev, headers = new_device(client, admin)
    t = time.time()
    send(client, headers, "health", [item("heartbeat", {"proc_fps": 20 + i, "queue_backlog": {"events": i}}, ts=t - 100 + i * 10) for i in range(5)])
    s = client.get("/api/v1/health/series", params={"hours": 1, "device_id": dev}, headers=admin).json()["series"][dev]
    assert s["proc_fps"] == [20, 21, 22, 23, 24] and s["backlog"] == [0, 1, 2, 3, 4]


def test_history_filters_pagination_and_csv(client, admin):
    dev, headers = new_device(client, admin)
    seed_checks(client, dev, headers)
    send(client, headers, "events", [item("check_started", {"session": "=HYPERLINK(1)"})])
    get = lambda **p: client.get("/api/v1/events", params={"device_id": dev, **p}, headers=admin).json()
    assert get()["total"] == 6
    assert get(kind="access_granted")["total"] == 3
    assert get(issue="goggles")["total"] == 1
    assert get(issue="gloves")["total"] == 1
    assert get(issue="glov")["total"] == 0                       # whole names only
    page = get(limit=2, offset=4)
    assert page["total"] == 6 and len(page["items"]) == 2
    assert get(since=time.time() + 100)["total"] == 0
    r = client.get("/api/v1/events/export.csv", params={"device_id": dev}, headers=admin)
    assert r.status_code == 200 and r.text.splitlines()[0].startswith("time_utc,device,event")
    assert len(r.text.strip().splitlines()) == 7
    assert "'=HYPERLINK" in r.text and ",=HYPERLINK" not in r.text      # no spreadsheet formulas from device text
    assert client.get("/api/v1/events/export.csv").status_code == 401


# ---------- live updates ----------
def test_websocket_receives_live_events(client, admin):
    dev, headers = new_device(client, admin)
    token = admin["Authorization"][7:]
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": token})
        assert ws.receive_json()["type"] == "ready"
        send(client, headers, "events", [item("access_granted", {"session": "w1", "check_seconds": 1.2})])
        seen = set()
        for _ in range(6):
            msg = ws.receive_json()
            seen.add(msg["type"])
            if msg["type"] == "events":
                assert msg["items"][0]["device_id"] == dev and msg["items"][0]["kind"] == "access_granted"
            if {"events", "device"} <= seen:
                break
        assert {"events", "device"} <= seen


def test_websocket_rejects_bad_token(client):
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": "nope"})
        with pytest.raises(Exception):
            ws.receive_json()


def test_healthz(client):
    assert client.get("/healthz").json() == {"ok": True}
