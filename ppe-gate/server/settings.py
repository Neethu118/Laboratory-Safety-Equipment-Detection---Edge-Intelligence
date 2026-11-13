"""Server settings. Edit the constants, or override the ones that read the environment."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PPEGATE_DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

# SQLite by default. For PostgreSQL: postgresql+psycopg://user:password@host/dbname (pip install psycopg[binary])
DB_URL = os.environ.get("PPEGATE_DB_URL", f"sqlite:///{(DATA_DIR / 'gate.db').as_posix()}")

HOST = os.environ.get("PPEGATE_HOST", "0.0.0.0")
PORT = int(os.environ.get("PPEGATE_PORT", "8000"))
WEB_DIST = Path(os.environ.get("PPEGATE_WEB_DIST", BASE_DIR / "web" / "dist"))
CORS_ORIGINS = [o for o in os.environ.get("PPEGATE_CORS_ORIGINS", "").split(",") if o]   # only for a separate dev server

# First start with no users: this admin is created. With no password set, a random one is generated
# and printed once in the server log.
ADMIN_USERNAME = os.environ.get("PPEGATE_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("PPEGATE_ADMIN_PASSWORD", "")

TOKEN_HOURS = 8                  # dashboard sign-in lifetime
MIN_PASSWORD_LENGTH = 10
LOGIN_MAX_FAILURES = 5           # per username + client address
LOGIN_LOCK_SECONDS = 300

MAX_BODY = 2_000_000             # bytes, after decompression
MAX_ITEMS = 500                  # items per ingest batch
OFFLINE_AFTER = 60               # seconds without data before a device counts as offline
SWEEP_SECONDS = 10               # how often offline devices and alert rules are re-checked
HEALTH_RETENTION_DAYS = 30
EVENT_RETENTION_DAYS = 365
MAX_STATS_ROWS = 100_000
MAX_SERIES_POINTS = 1500         # health points returned per chart request
MAX_EXPORT_ROWS = 100_000

# Alert thresholds, checked against each online device's latest heartbeat
ALERT_CPU = 90                   # percent
ALERT_RAM = 90                   # percent
ALERT_DISK_GB = 2.0              # free space below this
ALERT_TEMP_C = 80.0
ALERT_BACKLOG = 200              # unsent items waiting on the device
ALERT_INFER_MS = 500             # average inference time above this
ALERT_FPS = 3.0                  # processing frame rate below this
ALERT_STALL_SECONDS = 30         # no model pass for this long while the program is still running
ALERT_EVENT_MAX_AGE = 3600       # no alert for a check older than this (e.g. delivered late after an outage); it stays in History
ALERT_CLOCK_SKEW = 30            # device clock differs from the server by more than this many seconds
ABANDON_WINDOW_MIN = 10          # alert when a device sees this many abandoned checks ...
ABANDON_BURST = 5                # ... within this many minutes


def _load_secret():
    from_env = os.environ.get("PPEGATE_SECRET_KEY")
    if from_env:
        return from_env
    path = DATA_DIR / "secret_key"
    if path.exists():
        return path.read_text().strip()
    key = secrets.token_urlsafe(48)
    path.write_text(key)
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return key


SECRET_KEY = _load_secret()      # signs dashboard sign-in tokens; kept in data/secret_key if not set
