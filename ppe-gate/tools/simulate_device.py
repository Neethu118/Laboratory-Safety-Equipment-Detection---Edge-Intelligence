"""Fake gate devices for trying the dashboard without a camera.

Signs in as an admin, creates the devices (or rotates their keys if they exist), uploads a few days
of history, then keeps sending live checks and heartbeats. Stop with Ctrl+C.
Settings are the constants below.
"""
import gzip
import json
import math
import os
import random
import time
import urllib.error
import urllib.request
import uuid

SERVER_URL = "http://127.0.0.1:8000"
ADMIN_USER = "admin"
ADMIN_PASSWORD = os.environ.get("PPEGATE_ADMIN_PASSWORD", "")
DEVICES = ["gate-lab-1", "gate-lab-2", "gate-store"]
HISTORY_HOURS = 72
LIVE_VISIT_EVERY = (6, 18)      # seconds between people arriving, per device (min, max)
HEARTBEAT_EVERY = 10
FLAKY_DEVICE = "gate-store"     # goes silent for a while, to show the offline alert
FLAKY_AFTER, FLAKY_FOR = 60, 120

ISSUES = ["gloves 1/2", "shoes 0/2", "goggles 0/1", "lab coat 0/1", "pants 0/1",
          "one person at a time", "full body not visible"]
ISSUE_WEIGHTS = [5, 3, 4, 2, 1, 3, 2]


def call(method, path, body=None, headers=None, gz=False):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", **(headers or {})}
    if gz and data:
        data = gzip.compress(data)
        h["Content-Encoding"] = "gzip"
    req = urllib.request.Request(SERVER_URL + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def get_device_keys():
    if not ADMIN_PASSWORD:
        raise SystemExit("Set PPEGATE_ADMIN_PASSWORD (or ADMIN_PASSWORD above) to the admin password.")
    status, reply = call("POST", "/api/v1/auth/login", {"username": ADMIN_USER, "password": ADMIN_PASSWORD})
    if status != 200:
        raise SystemExit(f"Could not sign in: {reply}")
    admin = {"Authorization": "Bearer " + reply["token"]}
    keys = {}
    for dev in DEVICES:
        status, reply = call("POST", "/api/v1/devices", {"device_id": dev}, admin)
        if status == 409:
            status, reply = call("POST", f"/api/v1/devices/{dev}/rotate-key", None, admin)
        keys[dev] = reply["api_key"]
    return keys


def item(kind, data, ts):
    return {"uid": uuid.uuid4().hex, "ts": ts, "kind": kind, "data": data}


def send(dev, key, channel, items):
    for i in range(0, len(items), 400):
        status, reply = call("POST", f"/api/v1/ingest/{channel}", {"items": items[i:i + 400]},
                             {"X-Device-Id": dev, "X-API-Key": key}, gz=True)
        if status != 200:
            print("send failed:", dev, channel, status, reply)
            return


def visit(t):
    """One person in front of the camera starting at time t. Returns the events they produce."""
    session = uuid.uuid4().hex[:12]
    roll = random.random()
    out = [item("check_started", {"session": session, "people_in_view": 2 if random.random() < 0.06 else 1}, t)]
    secs = round(random.uniform(1.4, 3.2), 2)
    if roll < 0.68:
        out += [item("access_granted", {"session": session, "check_seconds": secs, "missing_at_grant": []}, t + secs)]
    elif roll < 0.70:
        miss = random.choice(["goggles 0/1", "gloves 1/2"])
        out += [item("access_granted", {"session": session, "check_seconds": secs, "missing_at_grant": [miss]}, t + secs)]
    else:
        issues = random.choices(ISSUES, ISSUE_WEIGHTS, k=random.choice([1, 1, 2]))
        out.append(item("check_abandoned", {"session": session, "check_seconds": round(random.uniform(2, 9), 2),
                                            "last_issue": list(dict.fromkeys(issues))}, t + random.uniform(2, 9)))
    return out


def heartbeat(state, t):
    # drift around a typical value, so high readings are the exception
    state["cpu"] += (state["cpu0"] - state["cpu"]) * 0.15 + random.uniform(-4, 4)
    state["ram"] += (state["ram0"] - state["ram"]) * 0.05 + random.uniform(-0.8, 0.8)
    state["temp"] += (state["temp0"] - state["temp"]) * 0.1 + random.uniform(-0.8, 0.8)
    infer = max(15.0, random.gauss(state["infer"], 6))
    return item("heartbeat", {
        "uptime_s": int(t - state["start"]), "pipeline": "running", "proc_fps": round(random.gauss(24, 2.2), 1),
        "inferences": 10, "inferences_total": int((t - state["start"]) * 5), "last_inference_age_s": round(random.uniform(0.1, 1.5), 1),
        "infer_ms_avg": round(infer, 1), "infer_ms_max": round(infer * 1.8, 1), "disk_free_gb": round(state["disk"], 1),
        "temp_c": round(state["temp"], 1), "cpu_percent": round(state["cpu"], 1), "ram_percent": round(state["ram"], 1),
        "queue_backlog": {}, "last_send_ok_age_s": round(random.uniform(0.2, 2.5), 1), "send_failures": 0, "clock_skew_s": round(random.uniform(-0.4, 0.4), 1),
    }, t)


def new_state(now):
    cpu, ram, temp = random.uniform(20, 45), random.uniform(40, 60), random.uniform(52, 66)
    return {"start": now - 3 * 86400, "cpu": cpu, "ram": ram, "temp": temp, "cpu0": cpu, "ram0": ram, "temp0": temp,
            "infer": random.uniform(35, 60), "disk": random.uniform(8, 40)}


def backfill(dev, key, state, now):
    events, beats = [], []
    t = now - HISTORY_HOURS * 3600
    while t < now - 30:
        hour = time.localtime(t).tm_hour
        busy = 1.0 if 9 <= hour < 18 else 0.15           # most people arrive in working hours
        if random.random() < 0.016 * busy:
            events += visit(t)
        if int(t) % 60 == 0 or not beats:
            beats.append(heartbeat(state, t))
        t += 1
    send(dev, key, "health", [item("startup", {"software": "1.0", "model": "best.pt", "frame_stride": 5, "source": "camera",
                                               "compute": "cpu", "host": dev, "thresholds": {"default": 0.5, "goggles": 0.35}},
                               now - HISTORY_HOURS * 3600)] + beats)
    send(dev, key, "events", events)
    print(f"{dev}: uploaded {len(events)} events and {len(beats)} heartbeats")


def main():
    keys = get_device_keys()
    now = time.time()
    states = {d: new_state(now) for d in DEVICES}
    for dev in DEVICES:
        backfill(dev, keys[dev], states[dev], now)
    print("live: sending checks and heartbeats (Ctrl+C to stop)")
    started = time.time()
    next_visit = {d: started + random.uniform(*LIVE_VISIT_EVERY) for d in DEVICES}
    next_beat = {d: started for d in DEVICES}
    pending = {d: [] for d in DEVICES}               # events scheduled slightly in the future
    while True:
        now = time.time()
        for dev in DEVICES:
            silent = dev == FLAKY_DEVICE and FLAKY_AFTER < now - started < FLAKY_AFTER + FLAKY_FOR
            if now >= next_visit[dev]:
                pending[dev] += visit(now)
                next_visit[dev] = now + random.uniform(*LIVE_VISIT_EVERY)
            due = [e for e in pending[dev] if e["ts"] <= now]
            pending[dev] = [e for e in pending[dev] if e["ts"] > now]
            if due and not silent:
                send(dev, keys[dev], "events", due)
            if now >= next_beat[dev] and not silent:
                send(dev, keys[dev], "health", [heartbeat(states[dev], now)])
                next_beat[dev] = now + HEARTBEAT_EVERY
        time.sleep(0.5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
