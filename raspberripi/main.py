
import ast
import csv
import os
import time
import cv2

from ultralytics import YOLO
from functions import draw_detections, draw_hud, count_classes, show
from ppe_check import check_people, draw_people, draw_banner


# ---- paths ----
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.txt")


def load_config(path):
    cfg = {}

    with open(path) as f:
        for line in f:
            line = line.split("#")[0].strip()

            if "=" not in line:
                continue

            key, val = line.split("=", 1)
            val = val.strip()

            try:
                val = ast.literal_eval(val)
            except (ValueError, SyntaxError):
                pass  # keep as string

            cfg[key.strip()] = val

    return cfg


# ---- load configuration ----
cfg = load_config(CONFIG_PATH)

WEIGHTS = cfg["WEIGHTS"]
MODEL = cfg["MODEL"]
SOURCE = cfg["SOURCE"]
IMGSZ = cfg["IMGSZ"]
DEVICE = cfg["DEVICE"]
N = cfg["N"]
SHOW = cfg["SHOW"]
SAVE_LOG = cfg["SAVE_LOG"]
LOG_PATH = cfg["LOG_PATH"]
CAM_SIZE = cfg["CAM_SIZE"]
THRESHOLD = cfg["THRESHOLD"]
CLASS_THRESHOLD = cfg["CLASS_THRESHOLD"]
REQUIRED = cfg["REQUIRED"]

MODEL_CONF = min([THRESHOLD, *CLASS_THRESHOLD.values()])


# ---- resolve model path relative to main.py ----
if not os.path.isabs(MODEL):
    MODEL = os.path.join(BASE_DIR, MODEL)


# ---- detection conversion ----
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


# ---- load INT8 ONNX model ----
if not os.path.isfile(MODEL):
    raise FileNotFoundError(
        f"INT8 ONNX model not found: {MODEL}"
    )

print(f"Loading INT8 ONNX model: {MODEL}")

model = YOLO(MODEL, task="detect")

print("INT8 ONNX model loaded successfully.")


# ---- input setup ----
use_picam = SOURCE == "picamera"

if use_picam:
    from picamera2 import Picamera2

    picam = Picamera2()

    picam.configure(
        picam.create_video_configuration(
            main={"size": CAM_SIZE, "format": "RGB888"}
        )
    )

    picam.start()
    fps_src, total_frames = 30, 0

else:
    cap = cv2.VideoCapture(SOURCE)

    fps_src = cap.get(cv2.CAP_PROP_FPS) or 30
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))


# ---- optional log ----
log_file = log = None

if SAVE_LOG:
    log_file = open(LOG_PATH, "w", newline="")
    log = csv.writer(log_file)

    log.writerow([
        "frame", "time_s", "person", "status", "missing"
    ])


# ---- initialize runtime variables ----
frame_idx = 0
dets, people = [], []
proc_fps = 0.0
prev = time.time()


# ---- main detection loop ----
try:
    while True:

        if use_picam:
            frame = picam.capture_array()

        else:
            ok, frame = cap.read()

            if not ok:
                break

        inferred = frame_idx % N == 0

        if inferred:
            result = model.predict(
                frame,
                conf=MODEL_CONF,
                imgsz=IMGSZ,
                device=DEVICE,
                verbose=False
            )[0]

            dets = get_detections(result)
            people = check_people(dets, REQUIRED)

            if log:
                for i, p in enumerate(people):
                    log.writerow([
                        frame_idx,
                        f"{frame_idx / fps_src:.2f}",
                        i + 1,
                        "OK" if p["ok"] else "VIOLATION",
                        "; ".join(p["missing"])
                    ])

        # ---- draw detections and PPE status ----
        draw_detections(
            frame,
            [d for d in dets if d[1] != "person"]
        )

        draw_people(frame, people)
        draw_banner(frame, people)

        # ---- calculate processing FPS ----
        now = time.time()

        proc_fps = (
            0.9 * proc_fps
            + 0.1 / max(now - prev, 1e-6)
        )

        prev = now

        # ---- display HUD ----
        draw_hud(
            frame,
            frame_idx,
            total_frames,
            fps_src,
            proc_fps,
            N,
            inferred,
            THRESHOLD,
            count_classes(dets)
        )

        if SHOW and not show(frame):
            break

        frame_idx += 1


except KeyboardInterrupt:
    pass


finally:
    if use_picam:
        picam.stop()

    else:
        cap.release()

    if log_file:
        log_file.close()

    cv2.destroyAllWindows()
