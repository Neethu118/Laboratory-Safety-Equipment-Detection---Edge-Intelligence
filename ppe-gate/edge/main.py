import csv
import logging
import os
import time
import cv2
import torch
from ultralytics import YOLO

import log_setup
from functions import draw_detections, draw_hud, count_classes, show, init_window
from ppe_check import REQUIRED, check_people, draw_people, draw_banner
import gate
from gate import update, draw_gate, clear_pass
import gate_events
import device_health
import uplink

MODEL = "best.pt"
SOURCE = "video.mp4"   # use 0 for webcam
OUTPUT_DIR = "output"
OUTPUT = os.path.join(OUTPUT_DIR, "gate.mp4")
LOG_PATH = os.path.join(OUTPUT_DIR, "decisions.csv")
IMGSZ = 960
DEVICE = 0 if torch.cuda.is_available() else "cpu"            # "cpu" if no GPU
N = 5                  # run the model on every Nth frame
SHOW = True
SEND_TO_SERVER = True  # False: run standalone, nothing is queued or sent
SOFTWARE_VERSION = "1.0"

THRESHOLD = 0.5
CLASS_THRESHOLD = {"goggles": 0.35, "gloves": 0.35, "shoes": 0.35}
MODEL_CONF = min([THRESHOLD, *CLASS_THRESHOLD.values()])

READ_FAIL_LIMIT = 30   # consecutive failed camera reads before the camera counts as lost
REOPEN_WAIT = 5        # seconds to wait before reopening a lost camera
INFER_ERROR_LIMIT = 5  # consecutive model errors before the pipeline is reported as failing
STATS_LOG_SECONDS = 60 # how often to write a one-line status summary to the log

IS_FILE = isinstance(SOURCE, str) and os.path.isfile(SOURCE)

log_setup.setup()
log = logging.getLogger("main")


def get_detections(result):
    dets = []
    for box in result.boxes:
        cls_id = int(box.cls[0])
        name = result.names[cls_id]
        conf = float(box.conf[0])
        if conf >= CLASS_THRESHOLD.get(name, THRESHOLD):
            xyxy = tuple(int(v) for v in box.xyxy[0].tolist())
            dets.append((cls_id, name, conf, xyxy))
    return dets


def open_source():
    cap = cv2.VideoCapture(SOURCE)
    if not cap.isOpened():
        cap.release()
        return None
    return cap


log.info("starting PPE gate %s (source=%r, model=%s, device=%s, every %d frame(s))",
         SOFTWARE_VERSION, SOURCE, MODEL, DEVICE, N)
os.makedirs(OUTPUT_DIR, exist_ok=True)

try:
    model = YOLO(MODEL)
except Exception:
    log.critical("could not load the model %r", MODEL, exc_info=True)
    raise SystemExit(1)
log.info("model loaded")

cap = open_source()
if cap is None:
    log.critical("could not open the video source %r", SOURCE)
    raise SystemExit(1)
fps_src = cap.get(cv2.CAP_PROP_FPS) or 30
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
log.info("source opened: %dx%d at %.1f fps%s", w, h, fps_src, f", {total_frames} frames" if total_frames > 0 else "")
out = cv2.VideoWriter(OUTPUT, cv2.VideoWriter_fourcc(*"mp4v"), fps_src, (w, h))
if not out.isOpened():
    log.error("could not open the output video %s; the annotated video will not be saved", OUTPUT)
if SHOW:
    init_window(w, h)

log_file = open(LOG_PATH, "w", newline="")
log_csv = csv.writer(log_file)
log_csv.writerow(["frame", "time_s", "mode", "people_in_view", "reason", "missing"])

if SEND_TO_SERVER:
    uplink.start()
    device_health.start({
        "software": SOFTWARE_VERSION, "model": os.path.basename(MODEL), "imgsz": IMGSZ, "frame_stride": N,
        "thresholds": {"default": THRESHOLD, **CLASS_THRESHOLD}, "required_items": REQUIRED,
        "gate": {"window": gate.WINDOW, "accept_ratio": gate.ACCEPT_RATIO, "min_person_area": gate.MIN_PERSON_AREA,
                 "pass_hold_seconds": gate.PASS_HOLD_SECONDS, "min_aspect": gate.MIN_ASPECT, "min_iou": gate.MIN_IOU},
        "source": "video file" if IS_FILE else "camera",
    })

frame_idx = 0
dets, people = [], []
mode, reason, missing, n_near = "IDLE", "", [], 0
proc_fps = 0.0
prev = time.time()
read_failures = 0
camera_lost = False
infer_errors = 0
inferences = 0
infer_ms_sum = 0.0
last_summary = time.time()
exit_code = 0


def step_gate(people_now):
    """Update the gate and report the transition. Returns the new (mode, reason, missing, n_near)."""
    result = update(people_now, w, h, time.time())
    if SEND_TO_SERVER:
        gate_events.track(*result)
    return result


try:
    while True:
        ok, frame = cap.read()
        if not ok:
            if IS_FILE:
                log.info("end of the video")
                break
            read_failures += 1
            if read_failures == 1:
                log.warning("the camera returned no frame")
            if read_failures >= READ_FAIL_LIMIT:
                if not camera_lost:
                    camera_lost = True
                    log.error("camera lost after %d failed reads; trying to reopen it every %d s",
                              read_failures, REOPEN_WAIT)
                    device_health.set_pipeline("camera_lost")
                dets, people = [], []
                # keep the gate's timers running, so a held pass result still ends with no camera
                mode, reason, missing, n_near = step_gate([])
                cap.release()
                time.sleep(REOPEN_WAIT)
                cap = open_source()
                if cap is None:
                    log.warning("the camera is still unavailable")
                    cap = cv2.VideoCapture()       # an unopened capture: reads fail and we try again
                read_failures = READ_FAIL_LIMIT
            else:
                time.sleep(0.05)
            continue
        if read_failures:
            if camera_lost:
                log.info("camera recovered")
                device_health.set_pipeline("running")
            camera_lost = False
            read_failures = 0

        inferred = frame_idx % N == 0
        if inferred:
            try:
                t0 = time.perf_counter()
                result = model.predict(frame, conf=MODEL_CONF, imgsz=IMGSZ, device=DEVICE, verbose=False)[0]
                ms = (time.perf_counter() - t0) * 1000
                device_health.record_inference(ms)
                inferences += 1
                infer_ms_sum += ms
                if infer_errors:
                    log.info("the model is working again after %d error(s)", infer_errors)
                infer_errors = 0
                dets = get_detections(result)
                people = check_people(dets)
            except Exception:
                infer_errors += 1
                dets, people = [], []          # nobody is checked on a failed frame
                if infer_errors == 1 or infer_errors == INFER_ERROR_LIMIT:
                    log.error("model inference failed (%d in a row)", infer_errors, exc_info=True)
            mode, reason, missing, n_near = step_gate(people)
            if mode != "IDLE":
                log_csv.writerow([frame_idx, f"{frame_idx / fps_src:.2f}", mode, n_near, reason, "; ".join(missing)])

        draw_detections(frame, [d for d in dets if d[1] != "person"])
        draw_people(frame, people)
        draw_banner(frame, people)
        draw_gate(frame, mode, reason, missing)

        now = time.time()
        proc_fps = 0.9 * proc_fps + 0.1 / max(now - prev, 1e-6)
        prev = now
        device_health.record_fps(proc_fps)
        draw_hud(frame, frame_idx, total_frames, fps_src, proc_fps, N, inferred, THRESHOLD, count_classes(dets))

        out.write(frame)
        if SHOW and not show(frame):
            log.info("quit requested (q pressed)")
            break
        frame_idx += 1

        if now - last_summary >= STATS_LOG_SECONDS:
            log.info("running: %d frames, %d inferences (avg %.0f ms), %.1f fps, gate %s, unsent %s",
                     frame_idx, inferences, infer_ms_sum / max(inferences, 1), proc_fps, mode, uplink.backlog() or "none")
            inferences, infer_ms_sum, last_summary = 0, 0.0, now
except KeyboardInterrupt:
    log.info("stopped with Ctrl+C")
except Exception:
    log.critical("the main loop crashed", exc_info=True)
    exit_code = 1
finally:
    clear_pass()       # always end with no pass held, even on a crash or quit
    cap.release()
    out.release()
    log_file.close()
    cv2.destroyAllWindows()
    if SEND_TO_SERVER:
        gate_events.track("IDLE", "", [], 0)      # close a check that was still open
        device_health.stop()
        uplink.stop()
    log.info("saved video to %s, decision log to %s", OUTPUT, LOG_PATH)
    log.info("stopped after %d frames", frame_idx)

raise SystemExit(exit_code)
