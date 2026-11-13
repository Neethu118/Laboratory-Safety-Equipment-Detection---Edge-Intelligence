"""Device health channel: sampled in the background, independent of the gate logic.

Sends a heartbeat every HEALTH_INTERVAL seconds to the "health" channel of uplink. The main loop only
reports a few numbers (record_inference, record_fps, set_pipeline); everything else is read here.
"""
import logging
import platform
import shutil
import socket
import threading
import time
import uplink

try:
    import psutil
except ImportError:
    psutil = None
try:
    import torch
except ImportError:
    torch = None

log = logging.getLogger("health")

HEALTH_INTERVAL = 10.0    # seconds between heartbeats
DISK_PATH = "."           # drive to report free space for (e.g. the output folder)
THERMAL_FILE = "/sys/class/thermal/thermal_zone0/temp"    # Raspberry Pi and most Linux boards

_lock = threading.Lock()
_stop = threading.Event()
_thread = None
_infer_ms = []
_infer_total = 0
_last_infer = None
_proc_fps = 0.0
_pipeline = "running"      # running, camera_lost
_started = time.time()


def record_inference(ms):
    global _infer_total, _last_infer
    with _lock:
        _infer_ms.append(ms)
        _infer_total += 1
        _last_infer = time.time()


def record_fps(fps):
    global _proc_fps
    _proc_fps = fps


def set_pipeline(status):
    global _pipeline
    if status != _pipeline:
        log.warning("pipeline status: %s -> %s", _pipeline, status)
        _pipeline = status


def _gpu_ok():
    return torch is not None and torch.cuda.is_available()


def _temp_c():
    try:
        with open(THERMAL_FILE) as f:
            return round(int(f.read().strip()) / 1000, 1)
    except (OSError, ValueError):
        pass
    if psutil and hasattr(psutil, "sensors_temperatures"):
        try:
            readings = [t.current for group in psutil.sensors_temperatures().values() for t in group]
            return round(max(readings), 1) if readings else None
        except Exception:
            return None
    return None


def _snapshot():
    now = time.time()
    with _lock:
        ms = _infer_ms[:]
        _infer_ms.clear()
        total, last = _infer_total, _last_infer
    data = {
        "uptime_s": int(now - _started),
        "pipeline": _pipeline,
        "proc_fps": round(_proc_fps, 1),
        "inferences": len(ms),
        "inferences_total": total,
        "last_inference_age_s": round(now - (last or _started), 1),
        "infer_ms_avg": round(sum(ms) / len(ms), 1) if ms else None,
        "infer_ms_max": round(max(ms), 1) if ms else None,
        "disk_free_gb": round(shutil.disk_usage(DISK_PATH).free / 1e9, 1),
        "temp_c": _temp_c(),
        **uplink.status(),
    }
    if psutil:
        data["cpu_percent"] = psutil.cpu_percent()
        data["ram_percent"] = psutil.virtual_memory().percent
    if _gpu_ok():
        data["gpu_mem_mb"] = round(torch.cuda.memory_allocated() / 1e6)
    return data


def _loop():
    while not _stop.wait(HEALTH_INTERVAL):
        try:
            uplink.put("health", "heartbeat", _snapshot())
        except Exception:
            log.exception("could not collect a heartbeat")


def start(info=None):
    """info: a dict describing this run (model, thresholds, ...), shown on the device's page."""
    if psutil:
        psutil.cpu_percent()     # the first call returns 0.0; prime it
    uplink.put("health", "startup", {
        **(info or {}),
        "compute": torch.cuda.get_device_name(0) if _gpu_ok() else "cpu",
        "host": socket.gethostname(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "psutil": psutil is not None,
    })
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="health", daemon=True)
    _thread.start()
    log.info("health reporting started (every %.0f s)", HEALTH_INTERVAL)


def stop():
    _stop.set()
    uplink.put("health", "shutdown", {"uptime_s": int(time.time() - _started)})
    log.info("health reporting stopped")
