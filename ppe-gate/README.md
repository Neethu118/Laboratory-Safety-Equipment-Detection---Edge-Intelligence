# PPE gate

A camera station that checks lab PPE (one person at a time, full body visible) and reports to a monitoring dashboard.

```
edge/    runs on the gate device: detection, check logic, logging, buffered upload
server/  FastAPI: receives data, stores it, raises alerts, serves the dashboard
web/     React dashboard (built into web/dist and served by the server)
tools/   simulate_device.py: fake devices for trying the dashboard
tests/   pytest: server, gate logic, upload against a real server
```

## How the pieces talk

```
camera -> edge/main.py -> PPE check decision
                |
                +-> local queue (SQLite) -> gzip batches over HTTP -> server/ -> database -> dashboard (WebSocket for live updates)
```

The detection loop never waits for the network. Events (check started, check passed, check abandoned) and a heartbeat every 10 s go into a local queue. A background thread sends them in compressed batches, retries
with backoff and jitter, and keeps everything on disk if the server is down. Every item has a unique ID, so a
re-sent batch is never stored twice. No images or video are sent.

## Run the server

```
pip install -r requirements-server.txt
python run_server.py
```

Open http://localhost:8000. On the first start with no users, an `admin` user is created and its password is printed
once in the log. To choose it yourself: `PPEGATE_ADMIN_PASSWORD=... python run_server.py`.

Settings are the constants in `server/settings.py` (alert thresholds, retention, offline time). Secrets and paths can
be set with environment variables: `PPEGATE_SECRET_KEY`, `PPEGATE_DATA_DIR`, `PPEGATE_DB_URL`, `PPEGATE_PORT`.
Data and logs live in `data/` (`data/logs/server.log`).

PostgreSQL instead of SQLite: `pip install "psycopg[binary]"` and set
`PPEGATE_DB_URL=postgresql+psycopg://user:password@host/dbname`. Tables are created on start.

## Build the dashboard

```
cd web
npm install
npm run build        # writes web/dist, which the server serves
npm run dev          # optional: live-reloading dev server on :5173, forwards to the server on :8000
```

## Connect a gate

1. In the dashboard, open **Devices**, add a device (for example `gate-01`). Its key is shown once.
2. On the gate, put the three lines it shows into `edge/device_config.py`.
3. Run `python edge/main.py`. Settings are the constants at the top of `edge/main.py`.
   Set `SEND_TO_SERVER = False` to run without a server.

Install on the gate: `pip install ultralytics opencv-python psutil` (psutil gives CPU, memory and temperature).
The edge log is `edge/logs/edge.log`.

## Try it without a camera

```
PPEGATE_ADMIN_PASSWORD=<admin password> python tools/simulate_device.py
```

Creates three fake devices, uploads three days of history, then streams live checks. One device goes silent for two
minutes to show the offline alert.

## What the dashboard shows

- **Overview:** gates online, active alerts, last 24 hours, each device's state, live activity.
- **Statistics:** passed and abandoned checks over time, why checks were abandoned, which items were missing,
  check time, by-device totals. Every chart has a table view.
- **History:** search and filter by device, event, item, date and session; export CSV.
- **Devices:** health charts (frame rate, detection time, CPU and memory, temperature, unsent items), run settings,
  network state. Admins add devices, issue new keys and disable devices.
- **Alerts:** device problems clear by themselves; a check that passed with an item missing stays until an operator
  resolves it.
- **Users:** viewer (look), operator (also acknowledge alerts), admin (also manage devices and users).

## Alert rules

Device offline, camera lost, detection stalled (no model pass for 30 s), CPU, memory, disk, temperature, unsent
backlog, slow detection, low frame rate, wrong device clock, many abandoned checks in a short time, and a check passed
with an item missing. Thresholds are in `server/settings.py`.

## Tests

```
pip install pytest httpx opencv-python-headless
python -m pytest tests
```

## Before using it for real

- Put HTTPS in front of the server (a reverse proxy such as Caddy or nginx). Device keys and sign-in tokens are sent in
  every request.
- No hardware is connected. `signal_pass()` and `clear_pass()` in `edge/gate.py` do nothing; use them if you later add a light or buzzer.
- Back up `data/` (or the PostgreSQL database).
