import csv
import os
import time
import cv2
import torch
from ultralytics import YOLO
from functions import draw_detections, draw_hud, count_classes, show, init_window
from ppe_check import check_people, draw_people, draw_banner
from gate import update, draw_gate, lock_door
import uplink, gate_events, device_health

MODEL = "best.pt"
SOURCE = "video.mp4"   # use 0 for webcam
OUTPUT_DIR = "output"
OUTPUT = os.path.join(OUTPUT_DIR, "gate.mp4")
LOG_PATH = os.path.join(OUTPUT_DIR, "decisions.csv")
IMGSZ = 960
DEVICE = 0 if torch.cuda.is_available() else "cpu"            # "cpu" if no GPU
N = 5                  # run the model on every Nth frame
SHOW = True

THRESHOLD = 0.5
CLASS_THRESHOLD = {"goggles": 0.35, "gloves": 0.35, "shoes": 0.35}
MODEL_CONF = min([THRESHOLD, *CLASS_THRESHOLD.values()])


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


os.makedirs(OUTPUT_DIR, exist_ok=True)

model = YOLO(MODEL)
cap = cv2.VideoCapture(SOURCE)
fps_src = cap.get(cv2.CAP_PROP_FPS) or 30
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
out = cv2.VideoWriter(OUTPUT, cv2.VideoWriter_fourcc(*"mp4v"), fps_src, (w, h))
if SHOW:
    init_window(w, h)

log_file = open(LOG_PATH, "w", newline="")
log = csv.writer(log_file)
log.writerow(["frame", "time_s", "mode", "people_at_door", "reason", "missing"])

frame_idx = 0
dets, people = [], []
mode, missing = "IDLE", []
proc_fps = 0.0
prev = time.time()
GATE_REASONS = {"one person at a time", "full body not visible"}
uplink.start()
device_health.start()
try:
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        inferred = frame_idx % N == 0
        if inferred:
            t0 = time.time()
            result = model.predict(frame, conf=MODEL_CONF, imgsz=IMGSZ, device=DEVICE, verbose=False)[0]
            device_health.record_inference((time.time() - t0) * 1000)
            dets = get_detections(result)
            people = check_people(dets)
            mode, missing, n_near = update(people, w, h, time.time())
            gate_events.track(mode, missing, n_near)
            if mode != "IDLE":
                reason = "; ".join(m for m in missing if m in GATE_REASONS)
                ppe = "; ".join(m for m in missing if m not in GATE_REASONS)
                log.writerow([frame_idx, f"{frame_idx / fps_src:.2f}", mode, n_near, reason, ppe])

        draw_detections(frame, [d for d in dets if d[1] != "person"])
        draw_people(frame, people)
        draw_banner(frame, people)
        draw_gate(frame, mode, missing)

        now = time.time()
        proc_fps = 0.9 * proc_fps + 0.1 / max(now - prev, 1e-6)
        device_health.record_fps(proc_fps)
        prev = now
        draw_hud(frame, frame_idx, total_frames, fps_src, proc_fps, N, inferred, THRESHOLD, count_classes(dets))

        out.write(frame)
        if SHOW and not show(frame):
            break
        frame_idx += 1
finally:
    lock_door()        # always end locked, even on a crash or quit
    device_health.stop()
    uplink.stop()
    cap.release()
    out.release()
    log_file.close()
    cv2.destroyAllWindows()

print("Saved to:", OUTPUT)
print("Decision log:", LOG_PATH)