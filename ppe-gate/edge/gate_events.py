"""Project channel: one event per gate transition (not per frame).

Call track() right after gate.update(). Events go to the "events" channel of uplink.
"""
import logging
import time
import uuid
import uplink

log = logging.getLogger("events")

state = {"mode": "IDLE", "session": None, "started": 0.0, "last_issue": []}


def track(mode, reason, missing, n_near):
    s = state
    now = time.time()
    issue = [reason] if reason else list(missing)       # a gate reason or the missing PPE items
    if mode == "CHECKING":
        s["last_issue"] = issue

    prev = s["mode"]
    if mode == prev:
        return

    if mode == "CHECKING" and prev == "IDLE":
        s["session"] = uuid.uuid4().hex[:12]
        s["started"] = now
        s["last_issue"] = issue
        uplink.put("events", "check_started", {"session": s["session"], "people_in_view": n_near})
    elif mode == "GRANTED":
        # missing is whatever the final check lacked: a grant is allowed at ACCEPT_RATIO < 1
        uplink.put("events", "access_granted",
                   {"session": s["session"], "check_seconds": round(now - s["started"], 2),
                    "missing_at_grant": list(missing)})
    elif mode == "IDLE" and prev == "CHECKING":
        uplink.put("events", "check_abandoned",
                   {"session": s["session"], "check_seconds": round(now - s["started"], 2),
                    "last_issue": s["last_issue"]})

    log.debug("event: %s -> %s (session %s)", prev, mode, s["session"])
    s["mode"] = mode
