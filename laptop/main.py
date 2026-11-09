import csv
import os
import time
import cv2
import torch
from ultralytics import YOLO
from functions import draw_detections, draw_hud, count_classes, show, init_window
from ppe_check import check_people, draw_people, draw_banner

MODEL = "best.pt"
SOURCE = "video.mp4"  # use 0 for webcam
OUTPUT_DIR = r"C:\Users\Admin\Desktop\SEM 7\Edge intelligence\basic_system\output"
OUTPUT = os.path.join(OUTPUT_DIR, "compliance.mp4")
LOG_PATH = os.path.join(OUTPUT_DIR, "violations.csv")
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
""""if SHOW:
    init_window(w, h)"""
out = cv2.VideoWriter(OUTPUT, cv2.VideoWriter_fourcc(*"mp4v"), fps_src, (w, h))

log_file = open(LOG_PATH, "w", newline="")
log = csv.writer(log_file)
log.writerow(["frame", "time_s", "person", "status", "missing"])

frame_idx = 0
dets, people = [], []
proc_fps = 0.0
prev = time.time()

while True:
    ok, frame = cap.read()
    if not ok:
        break

    inferred = frame_idx % N == 0
    if inferred:
        result = model.predict(frame, conf=MODEL_CONF, imgsz=IMGSZ, device=DEVICE, verbose=False)[0]
        dets = get_detections(result)
        people = check_people(dets)
        for i, p in enumerate(people):
            log.writerow([frame_idx, f"{frame_idx / fps_src:.2f}", i + 1,
                          "OK" if p["ok"] else "VIOLATION", "; ".join(p["missing"])])

    draw_detections(frame, [d for d in dets if d[1] != "person"])   # PPE items
    draw_people(frame, people)                                      # person boxes with verdict
    draw_banner(frame, people)

    now = time.time()
    proc_fps = 0.9 * proc_fps + 0.1 / max(now - prev, 1e-6)
    prev = now
    draw_hud(frame, frame_idx, total_frames, fps_src, proc_fps, N, inferred, THRESHOLD, count_classes(dets))

    out.write(frame)
    if SHOW and not show(frame):
        break
    frame_idx += 1

cap.release()
out.release()
log_file.close()
cv2.destroyAllWindows()
print("Saved to:", OUTPUT)
print("Violation log:", LOG_PATH)