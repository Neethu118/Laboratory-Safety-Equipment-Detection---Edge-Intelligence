"""Project channel: one event per gate transition (not per frame).

Call track() right after gate.update(). Events go to the "events" channel of uplink.
"""
import time
import uuid
import uplink

state = {"mode": "IDLE", "session": None, "started": 0.0, "last_issue": []}


def track(mode, missing, n_near):
    s = state
    now = time.time()
    if mode == "CHECKING":
        s["last_issue"] = list(missing)    # PPE items or a gate reason like "one person at a time"

    prev = s["mode"]
    if mode == prev:
        return

    if mode == "CHECKING" and prev == "IDLE":
        s["session"] = uuid.uuid4().hex[:12]
        s["started"] = now
        s["last_issue"] = list(missing)
        uplink.put("events", "check_started",
                   {"session": s["session"], "people_at_door": n_near})
    elif mode == "GRANTED":
        # missing is whatever the final frame lacked: the grant is allowed at ACCEPT_RATIO < 1
        uplink.put("events", "access_granted",
                   {"session": s["session"], "check_seconds": round(now - s["started"], 2),
                    "missing_at_grant": list(missing)})
    elif mode == "IDLE" and prev == "CHECKING":
        uplink.put("events", "check_abandoned",
                   {"session": s["session"], "check_seconds": round(now - s["started"], 2),
                    "last_issue": s["last_issue"]})
    elif mode == "IDLE" and prev == "GRANTED":
        uplink.put("events", "door_relocked", {"session": s["session"]})

    s["mode"] = mode
