"""Database layer: SQLAlchemy Core tables and plain query functions. SQLite or PostgreSQL."""
import hashlib
import json
import secrets
import time

from sqlalchemy import (Boolean, Column, Float, Index, Integer, MetaData, String, Table, Text,
                        UniqueConstraint, create_engine, delete, event, func, insert, select, update)

from server import settings

_sqlite = settings.DB_URL.startswith("sqlite")
engine = create_engine(settings.DB_URL, pool_pre_ping=True,
                       **({"connect_args": {"check_same_thread": False, "timeout": 10}} if _sqlite else {}))

if _sqlite:
    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()
    from sqlalchemy.dialects.sqlite import insert as dialect_insert
else:
    from sqlalchemy.dialects.postgresql import insert as dialect_insert

md = MetaData()
users = Table("users", md,
              Column("username", String(64), primary_key=True),
              Column("password_hash", String(256), nullable=False),
              Column("role", String(16), nullable=False),
              Column("enabled", Boolean, nullable=False, default=True),
              Column("created", Float))
devices = Table("devices", md,
                Column("device_id", String(32), primary_key=True),
                Column("key_hash", String(64), nullable=False),
                Column("enabled", Boolean, nullable=False, default=True),
                Column("created", Float),
                Column("last_seen", Float),
                Column("info", Text))                 # JSON from the device's last startup
events = Table("events", md,
               Column("id", Integer, primary_key=True, autoincrement=True),
               Column("device_id", String(32), nullable=False),
               Column("uid", String(64), nullable=False),
               Column("occurred", Float, nullable=False),    # when it happened (device clock, sanity-checked)
               Column("received", Float, nullable=False),
               Column("kind", String(32), nullable=False),
               Column("session", String(32)),
               Column("check_seconds", Float),
               Column("issues", Text, nullable=False, default=""),   # ",goggles,gloves," for filtering
               Column("data", Text, nullable=False),
               UniqueConstraint("device_id", "uid", name="uq_events_device_uid"),
               Index("ix_events_occurred", "occurred"),
               Index("ix_events_device_occurred", "device_id", "occurred"),
               Index("ix_events_kind", "kind"))
health = Table("health", md,
               Column("id", Integer, primary_key=True, autoincrement=True),
               Column("device_id", String(32), nullable=False),
               Column("uid", String(64), nullable=False),
               Column("occurred", Float, nullable=False),
               Column("received", Float, nullable=False),
               Column("kind", String(32), nullable=False),
               Column("data", Text, nullable=False),
               UniqueConstraint("device_id", "uid", name="uq_health_device_uid"),
               Index("ix_health_occurred", "occurred"),
               Index("ix_health_device_occurred", "device_id", "occurred"))
alerts = Table("alerts", md,
               Column("id", Integer, primary_key=True, autoincrement=True),
               Column("device_id", String(32), nullable=False),
               Column("rule", String(80), nullable=False),
               Column("severity", String(16), nullable=False),
               Column("message", Text, nullable=False),
               Column("status", String(16), nullable=False),        # open, acknowledged, resolved
               Column("opened", Float, nullable=False),
               Column("updated", Float, nullable=False),
               Column("resolved_at", Float),
               Column("acked_by", String(64)),
               Column("acked_at", Float),
               Index("ix_alerts_lookup", "device_id", "rule", "status"),
               Index("ix_alerts_status", "status"))


def init():
    md.create_all(engine)


def hash_key(key):
    # device keys are long random tokens, so a plain SHA-256 is enough (no password-style stretching)
    return hashlib.sha256(key.encode()).hexdigest()


def issue_name(m):
    """'goggles 0/1' -> 'goggles'; gate reasons like 'one person at a time' are kept whole."""
    parts = m.split()
    return m.rsplit(" ", 1)[0] if parts and "/" in parts[-1] else m


def _rows(result):
    return [dict(r._mapping) for r in result]


# ---------- users ----------
def get_user(username):
    with engine.connect() as c:
        r = c.execute(select(users).where(func.lower(users.c.username) == username.lower())).first()
    return dict(r._mapping) if r else None


def count_users():
    with engine.connect() as c:
        return c.execute(select(func.count()).select_from(users)).scalar()


def list_users():
    with engine.connect() as c:
        return _rows(c.execute(select(users.c.username, users.c.role, users.c.enabled, users.c.created)
                               .order_by(users.c.username)))


def create_user(username, password_hash, role):
    with engine.begin() as c:
        c.execute(insert(users).values(username=username, password_hash=password_hash, role=role,
                                       enabled=True, created=time.time()))


def update_user(username, **fields):
    with engine.begin() as c:
        c.execute(update(users).where(users.c.username == username).values(**fields))


# ---------- devices ----------
def create_device(device_id):
    """Returns the new key (shown once), or None if the device already exists."""
    key = secrets.token_urlsafe(32)
    with engine.begin() as c:
        if c.execute(select(devices.c.device_id).where(devices.c.device_id == device_id)).first():
            return None
        c.execute(insert(devices).values(device_id=device_id, key_hash=hash_key(key), enabled=True,
                                         created=time.time(), last_seen=None, info=None))
    return key


def rotate_device_key(device_id):
    key = secrets.token_urlsafe(32)
    with engine.begin() as c:
        n = c.execute(update(devices).where(devices.c.device_id == device_id).values(key_hash=hash_key(key))).rowcount
    return key if n else None


def set_device_enabled(device_id, enabled):
    with engine.begin() as c:
        return c.execute(update(devices).where(devices.c.device_id == device_id).values(enabled=enabled)).rowcount > 0


def get_device(device_id):
    with engine.connect() as c:
        r = c.execute(select(devices).where(devices.c.device_id == device_id)).first()
    return dict(r._mapping) if r else None


def list_devices():
    with engine.connect() as c:
        return _rows(c.execute(select(devices).order_by(devices.c.created, devices.c.device_id)))


def touch_device(device_id, now, info=None):
    values = {"last_seen": now}
    if info is not None:
        values["info"] = json.dumps(info)
    with engine.begin() as c:
        c.execute(update(devices).where(devices.c.device_id == device_id).values(**values))


def device_status(row, now):
    if not row["enabled"]:
        return "disabled"
    if row["last_seen"] is None:
        return "never seen"
    return "offline" if now - row["last_seen"] > settings.OFFLINE_AFTER else "online"


# ---------- ingest ----------
def effective_time(ts, received):
    """A device with a wrong clock must not put events in the future or decades in the past."""
    if ts > received + 60 or ts < received - 90 * 86400:
        return received
    return ts


def _insert_new(table, device_id, rows):
    """Insert rows whose (device_id, uid) is not stored yet. Returns the rows that were new."""
    if not rows:
        return []
    seen, fresh = set(), []
    with engine.begin() as c:
        existing = {u for (u,) in c.execute(select(table.c.uid).where(
            table.c.device_id == device_id, table.c.uid.in_([r["uid"] for r in rows])))}
        for r in rows:
            if r["uid"] in existing or r["uid"] in seen:
                continue
            seen.add(r["uid"])
            fresh.append(r)
        if fresh:
            c.execute(dialect_insert(table).values(fresh)
                      .on_conflict_do_nothing(index_elements=["device_id", "uid"]))
    return fresh


def store_events(device_id, items, received):
    rows = []
    for it in items:
        data = it["data"]
        names = [issue_name(m) for m in list(data.get("missing_at_grant") or []) + list(data.get("last_issue") or [])
                 if isinstance(m, str)]
        secs = data.get("check_seconds")
        rows.append({"device_id": device_id, "uid": it["uid"], "occurred": effective_time(it["ts"], received),
                     "received": received, "kind": it["kind"],
                     "session": str(data["session"])[:32] if data.get("session") else None,
                     "check_seconds": float(secs) if isinstance(secs, (int, float)) else None,
                     "issues": "," + ",".join(names) + "," if names else "",
                     "data": json.dumps(data)})
    return _insert_new(events, device_id, rows)


def store_health(device_id, items, received):
    rows = [{"device_id": device_id, "uid": it["uid"], "occurred": effective_time(it["ts"], received),
             "received": received, "kind": it["kind"], "data": json.dumps(it["data"])} for it in items]
    return _insert_new(health, device_id, rows)


# ---------- reading ----------
def _event_conds(device_id=None, kind=None, issue=None, since=None, until=None, session=None):
    conds = []
    if device_id:
        conds.append(events.c.device_id == device_id)
    if kind:
        conds.append(events.c.kind == kind)
    if issue:
        conds.append(events.c.issues.like(f"%,{issue.replace('%', '').replace('_', '')},%"))
    if since is not None:
        conds.append(events.c.occurred >= since)
    if until is not None:
        conds.append(events.c.occurred <= until)
    if session:
        conds.append(events.c.session == session)
    return conds


def _event_out(r):
    r["data"] = json.loads(r["data"])
    return r


def query_events(limit, offset=0, **filters):
    conds = _event_conds(**filters)
    with engine.connect() as c:
        total = c.execute(select(func.count()).select_from(events).where(*conds)).scalar()
        rows = _rows(c.execute(select(events).where(*conds)
                               .order_by(events.c.occurred.desc(), events.c.id.desc()).limit(limit).offset(offset)))
    return total, [_event_out(r) for r in rows]


def iter_events(limit, **filters):
    conds = _event_conds(**filters)
    with engine.connect() as c:
        for r in c.execute(select(events).where(*conds)
                           .order_by(events.c.occurred.desc(), events.c.id.desc()).limit(limit)):
            yield _event_out(dict(r._mapping))


def completed_checks(since, device_id=None):
    """Granted and abandoned checks: (device_id, occurred, kind, check_seconds, issues)."""
    conds = [events.c.occurred >= since, events.c.kind.in_(["access_granted", "check_abandoned"])]
    if device_id:
        conds.append(events.c.device_id == device_id)
    with engine.connect() as c:
        return [tuple(r) for r in c.execute(
            select(events.c.device_id, events.c.occurred, events.c.kind, events.c.check_seconds, events.c.issues)
            .where(*conds).order_by(events.c.occurred.desc()).limit(settings.MAX_STATS_ROWS))]


def count_events(device_id, kind, since):
    with engine.connect() as c:
        return c.execute(select(func.count()).select_from(events).where(
            events.c.device_id == device_id, events.c.kind == kind, events.c.occurred >= since)).scalar()


def latest_heartbeat(device_id):
    with engine.connect() as c:
        r = c.execute(select(health.c.occurred, health.c.received, health.c.data)
                      .where(health.c.device_id == device_id, health.c.kind == "heartbeat")
                      .order_by(health.c.occurred.desc(), health.c.id.desc()).limit(1)).first()
    return {"occurred": r.occurred, "received": r.received, "data": json.loads(r.data)} if r else None


def health_series(since, device_id=None):
    conds = [health.c.kind == "heartbeat", health.c.occurred >= since]
    if device_id:
        conds.append(health.c.device_id == device_id)
    with engine.connect() as c:
        n = c.execute(select(func.count()).select_from(health).where(*conds)).scalar()
        stride = max(1, n // settings.MAX_SERIES_POINTS)       # thin out long ranges
        if stride > 1:
            conds.append(health.c.id % stride == 0)
        rows = c.execute(select(health.c.device_id, health.c.occurred, health.c.data)
                         .where(*conds).order_by(health.c.occurred)).all()
    return [(d, t, json.loads(x)) for d, t, x in rows]


# ---------- alerts ----------
def find_active_alert(device_id, rule):
    with engine.connect() as c:
        r = c.execute(select(alerts).where(alerts.c.device_id == device_id, alerts.c.rule == rule,
                                           alerts.c.status.in_(["open", "acknowledged"]))).first()
    return dict(r._mapping) if r else None


def open_alert(device_id, rule, severity, message):
    now = time.time()
    with engine.begin() as c:
        res = c.execute(insert(alerts).values(device_id=device_id, rule=rule, severity=severity, message=message,
                                              status="open", opened=now, updated=now))
        aid = res.inserted_primary_key[0]
        return dict(c.execute(select(alerts).where(alerts.c.id == aid)).first()._mapping)


def resolve_alert(alert_id):
    now = time.time()
    with engine.begin() as c:
        c.execute(update(alerts).where(alerts.c.id == alert_id).values(status="resolved", resolved_at=now, updated=now))
        return dict(c.execute(select(alerts).where(alerts.c.id == alert_id)).first()._mapping)


def ack_alert(alert_id, username):
    """Open -> acknowledged. Returns the alert, or None if it is missing or not open."""
    now = time.time()
    with engine.begin() as c:
        n = c.execute(update(alerts).where(alerts.c.id == alert_id, alerts.c.status == "open")
                      .values(status="acknowledged", acked_by=username, acked_at=now, updated=now)).rowcount
        r = c.execute(select(alerts).where(alerts.c.id == alert_id)).first()
    return dict(r._mapping) if (n and r) else None


def get_alert(alert_id):
    with engine.connect() as c:
        r = c.execute(select(alerts).where(alerts.c.id == alert_id)).first()
    return dict(r._mapping) if r else None


def list_alerts(status, limit, device_id=None):
    conds = []
    if status == "active":
        conds.append(alerts.c.status.in_(["open", "acknowledged"]))
    elif status != "all":
        conds.append(alerts.c.status == status)
    if device_id:
        conds.append(alerts.c.device_id == device_id)
    with engine.connect() as c:
        return _rows(c.execute(select(alerts).where(*conds).order_by(alerts.c.opened.desc()).limit(limit)))


def active_alert_counts():
    with engine.connect() as c:
        return dict(c.execute(select(alerts.c.device_id, func.count()).where(
            alerts.c.status.in_(["open", "acknowledged"])).group_by(alerts.c.device_id)).all())


# ---------- housekeeping ----------
def purge_old(now=None):
    now = now or time.time()
    with engine.begin() as c:
        h = c.execute(delete(health).where(health.c.occurred < now - settings.HEALTH_RETENTION_DAYS * 86400)).rowcount
        e = c.execute(delete(events).where(events.c.occurred < now - settings.EVENT_RETENTION_DAYS * 86400)).rowcount
        a = c.execute(delete(alerts).where(alerts.c.status == "resolved",
                                           alerts.c.updated < now - settings.EVENT_RETENTION_DAYS * 86400)).rowcount
    return h, e, a
