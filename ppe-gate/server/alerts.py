"""Alert rules. Two kinds:

- condition alerts (device offline, high CPU, ...): opened when the condition appears and
  resolved automatically when it clears;
- event alerts (check passed with an item missing): opened per event and resolved by an operator.
"""
import logging
import time

from server import db, settings

log = logging.getLogger("server.alerts")

# rule name -> default severity; a rule is only evaluated for devices that are online (except "offline")
CONDITION_RULES = ["offline", "stalled", "camera", "cpu", "ram", "disk", "temp", "backlog",
                   "slow", "fps", "clock", "abandon_burst"]


def _conditions(dev, status, now):
    """Returns {rule: (severity, message)} for the conditions that are true right now."""
    out = {}
    if status == "offline":
        out["offline"] = ("critical", f"No data for {_age(now - dev['last_seen'])}")
    if status != "online":
        return out
    hb = db.latest_heartbeat(dev["device_id"])
    hb = hb["data"] if hb else {}

    def num(key):
        v = hb.get(key)
        return v if isinstance(v, (int, float)) else None

    if hb.get("pipeline") == "camera_lost":
        out["camera"] = ("critical", "The camera is not delivering frames")
    stall = num("last_inference_age_s")
    if stall is not None and stall > settings.ALERT_STALL_SECONDS and hb.get("pipeline") != "camera_lost":
        out["stalled"] = ("critical", f"Detection has stopped (no model pass for {_age(stall)})")
    if num("cpu_percent") is not None and num("cpu_percent") >= settings.ALERT_CPU:
        out["cpu"] = ("warning", f"CPU at {num('cpu_percent'):.0f}%")
    if num("ram_percent") is not None and num("ram_percent") >= settings.ALERT_RAM:
        out["ram"] = ("warning", f"Memory at {num('ram_percent'):.0f}%")
    if num("disk_free_gb") is not None and num("disk_free_gb") < settings.ALERT_DISK_GB:
        out["disk"] = ("warning", f"Only {num('disk_free_gb'):.1f} GB of disk space left")
    if num("temp_c") is not None and num("temp_c") >= settings.ALERT_TEMP_C:
        out["temp"] = ("warning", f"Device temperature is {num('temp_c'):.0f} °C")
    backlog = sum((hb.get("queue_backlog") or {}).values())
    if backlog >= settings.ALERT_BACKLOG:
        out["backlog"] = ("warning", f"{backlog} items are waiting to be sent to the server")
    if num("infer_ms_avg") is not None and num("infer_ms_avg") > settings.ALERT_INFER_MS:
        out["slow"] = ("warning", f"Detection is slow ({num('infer_ms_avg'):.0f} ms per pass)")
    if num("proc_fps") is not None and num("proc_fps") < settings.ALERT_FPS:
        out["fps"] = ("warning", f"Frame rate is low ({num('proc_fps'):.1f} per second)")
    if num("clock_skew_s") is not None and abs(num("clock_skew_s")) > settings.ALERT_CLOCK_SKEW:
        out["clock"] = ("warning", f"Device clock is off by {abs(num('clock_skew_s')):.0f} s")
    n = db.count_events(dev["device_id"], "check_abandoned", now - settings.ABANDON_WINDOW_MIN * 60)
    if n >= settings.ABANDON_BURST:
        out["abandon_burst"] = ("warning", f"{n} checks abandoned in the last {settings.ABANDON_WINDOW_MIN} minutes")
    return out


def _age(s):
    s = int(s)
    return f"{s} s" if s < 120 else f"{round(s / 60)} min" if s < 7200 else f"{round(s / 3600)} h"


def evaluate_device(dev, now=None):
    """Open and resolve condition alerts for one device. Returns [(action, alert)]."""
    now = now or time.time()
    status = db.device_status(dev, now)
    wanted = {} if status == "disabled" else _conditions(dev, status, now)
    changes = []
    for rule in CONDITION_RULES:
        active = db.find_active_alert(dev["device_id"], rule)
        if rule in wanted and not active:
            alert = db.open_alert(dev["device_id"], rule, *wanted[rule])
            log.warning("alert opened: %s %s: %s", dev["device_id"], rule, alert["message"])
            changes.append(("opened", alert))
        elif rule not in wanted and active and (status == "online" or rule == "offline" or status == "disabled"):
            alert = db.resolve_alert(active["id"])
            log.info("alert resolved: %s %s", dev["device_id"], rule)
            changes.append(("resolved", alert))
    return changes


def on_events(device_id, new_rows):
    """Event alerts for newly stored events, plus a fresh evaluation of the device's conditions."""
    changes = []
    cutoff = time.time() - settings.ALERT_EVENT_MAX_AGE
    for r in new_rows:
        if r["kind"] == "access_granted" and r["issues"] and r["occurred"] >= cutoff:
            names = [n for n in r["issues"].split(",") if n]
            rule = f"granted_missing:{r['session'] or r['uid']}"
            if not db.find_active_alert(device_id, rule):
                alert = db.open_alert(device_id, rule, "warning", f"Check passed with {', '.join(names)} missing")
                log.warning("alert opened: %s %s", device_id, alert["message"])
                changes.append(("opened", alert))
    dev = db.get_device(device_id)
    if dev:
        changes += evaluate_device(dev)
    return changes


def sweep():
    """Re-check every device (catches devices that went silent). Returns (changes, {device_id: status})."""
    now = time.time()
    changes, statuses = [], {}
    for dev in db.list_devices():
        statuses[dev["device_id"]] = db.device_status(dev, now)
        changes += evaluate_device(dev, now)
    return changes, statuses


def to_json(a):
    return {k: a[k] for k in ("id", "device_id", "rule", "severity", "message", "status", "opened", "updated",
                              "resolved_at", "acked_by", "acked_at")}
