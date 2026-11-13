"""Statistics for the dashboard, computed from completed checks."""
import time
from collections import Counter

from server import db, settings


def bucket_size(hours):
    return 300 if hours <= 3 else 900 if hours <= 12 else 3600 if hours <= 72 else 86400


def compute(hours, device_id=None, tz_minutes=0):
    """tz_minutes is the viewer's UTC offset, so day and hour buckets line up with local clock time
    (matters for zones such as +05:30)."""
    now = time.time()
    since = now - hours * 3600
    bucket_s = bucket_size(hours)
    off = tz_minutes * 60
    rows = db.completed_checks(since, device_id)

    buckets, per_device = {}, {}
    secs = []
    abandoned_issues, granted_missing = Counter(), Counter()
    granted = abandoned = grants_missing = 0
    for dev, occurred, kind, check_seconds, issues in rows:
        slot = buckets.setdefault(int((occurred + off) // bucket_s * bucket_s - off), [0, 0])
        pd = per_device.setdefault(dev, {"granted": 0, "abandoned": 0})
        names = [n for n in issues.split(",") if n]
        if kind == "access_granted":
            granted += 1
            slot[0] += 1
            pd["granted"] += 1
            if check_seconds is not None:
                secs.append(check_seconds)
            if names:
                grants_missing += 1
                granted_missing.update(names)
        else:
            abandoned += 1
            slot[1] += 1
            pd["abandoned"] += 1
            abandoned_issues.update(names)

    secs.sort()
    timing = {"median": None, "p90": None}
    if secs:
        timing = {"median": secs[len(secs) // 2], "p90": secs[min(len(secs) - 1, int(len(secs) * 0.9))]}
    total = granted + abandoned
    return {
        "now": now, "hours": hours, "bucket_s": bucket_s,
        "totals": {"checks": total, "granted": granted, "abandoned": abandoned,
                   "abandon_rate": abandoned / total if total else None, "granted_with_missing": grants_missing},
        "check_seconds": timing,
        "buckets": [[t, g, a] for t, (g, a) in sorted(buckets.items())],
        "per_device": per_device,
        "issues": {"abandoned": abandoned_issues.most_common(10),
                   "granted_with_missing": granted_missing.most_common(10)},
        "truncated": len(rows) >= settings.MAX_STATS_ROWS,
    }


SERIES_FIELDS = ["proc_fps", "infer_ms_avg", "infer_ms_max", "cpu_percent", "ram_percent",
                 "temp_c", "gpu_mem_mb", "disk_free_gb", "last_send_ok_age_s"]


def series(hours, device_id=None):
    now = time.time()
    out = {}
    for dev, occurred, data in db.health_series(now - hours * 3600, device_id):
        s = out.setdefault(dev, {"t": [], "backlog": [], **{f: [] for f in SERIES_FIELDS}})
        s["t"].append(occurred)
        s["backlog"].append(sum((data.get("queue_backlog") or {}).values()))
        for f in SERIES_FIELDS:
            s[f].append(data.get(f))
    return {"now": now, "hours": hours, "series": out}
