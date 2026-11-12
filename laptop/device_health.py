"""Device health channel: sampled in the background, independent of the gate logic.

Sends a heartbeat every HEALTH_INTERVAL seconds to the "health" channel of uplink.
The main loop only reports two numbers (record_fps, record_inference).
"""
import shutil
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

HEALTH_INTERVAL = 10.0    # seconds between heartbeats
DISK_PATH = "."           # drive to report free space for (e.g. the output folder)

_lock = threading.Lock()
_stop = threading.Event()
_thread = None
_infer_ms = []
_proc_fps = 0.0
_started = time.time()


def record_inference(ms):
    with _lock:
        _infer_ms.append(ms)


def record_fps(fps):
    global _proc_fps
    _proc_fps = fps


def _gpu_ok():
    return torch is not None and torch.cuda.is_available()


def _snapshot():
    with _lock:
        ms = _infer_ms[:]
        _infer_ms.clear()
    data = {
        "uptime_s": int(time.time() - _started),
        "proc_fps": round(_proc_fps, 1),
        "inferences": len(ms),
        "infer_ms_avg": round(sum(ms) / len(ms), 1) if ms else None,
        "infer_ms_max": round(max(ms), 1) if ms else None,
        "disk_free_gb": round(shutil.disk_usage(DISK_PATH).free / 1e9, 1),
        "queue_backlog": uplink.backlog(),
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
        except Exception as e:
            print("device_health: snapshot failed:", e)


def start():
    global _thread
    if psutil:
        psutil.cpu_percent()     # first call returns 0.0; prime it
    uplink.put("health", "startup", {
        "compute": torch.cuda.get_device_name(0) if _gpu_ok() else "cpu",
        "psutil": psutil is not None,
    })
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True)
    _thread.start()


def stop():
    _stop.set()
    uplink.put("health", "shutdown", {"uptime_s": int(time.time() - _started)})
