import ast
import csv
import os
import time
import cv2
import numpy as np

from ultralytics import YOLO
from functions import draw_detections, draw_hud, count_classes, show
from ppe_check import check_people, draw_people, draw_banner
from gate import update, draw_gate, lock_door

# ---- Raspberry Pi GPIO / LED imports ----
from gpiozero import LED
from gpiozero.pins.lgpio import LGPIOFactory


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
                pass

            cfg[key.strip()] = val

    return cfg


# ---- load configuration ----
cfg = load_config(CONFIG_PATH)

MODEL = cfg["MODEL"]
SOURCE = cfg["SOURCE"]
IMGSZ = 416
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


# ==========================================================
#                  RASPBERRY PI LED SETUP
# ==========================================================

# BCM GPIO 17 = Physical pin 11 = Green LED
# BCM GPIO 27 = Physical pin 15 = Red LED

gpio_factory = LGPIOFactory()

green_led = LED(17, pin_factory=gpio_factory)
red_led = LED(22, pin_factory=gpio_factory)

# Initially turn both LEDs OFF
green_led.off()
red_led.off()


def update_leds(people):
    """
    Green LED: all detected people satisfy PPE requirements.
    Red LED: at least one detected person is missing PPE.
    Both OFF: no person detected.
    """

    if not people:
        green_led.off()
        red_led.off()

    elif all(person["ok"] for person in people):
        green_led.on()
        red_led.off()

    else:
        green_led.off()
        red_led.on()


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


# ---- load pruned ONNX model ----
if not os.path.isfile(MODEL):
    raise FileNotFoundError(
        f"Pruned ONNX model not found: {MODEL}"
    )

print(f"Loading pruned ONNX model: {MODEL}")

model = YOLO(MODEL, task="detect")

print("Pruned ONNX model loaded successfully.")
print("Model classes:", model.names)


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
        "frame", "time_s", "mode", "people_at_door", "reason", "missing"
    ])

GATE_REASONS = {"one person at a time", "full body not visible"}


# ---- initialize runtime variables ----
frame_idx = 0
dets, people = [], []
mode, missing = "IDLE", []

proc_fps = 0.0
prev = time.time()


# ---- latency measurement variables ----
latencies = []
last_latency = 0.0
BATCH_SIZE = 100


# ==========================================================
#                    MAIN DETECTION LOOP
# ==========================================================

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

            # ---- start latency timer ----
            start_time = time.perf_counter()

            result = model.predict(
                frame,
                conf=MODEL_CONF,
                imgsz=IMGSZ,
                device=DEVICE,
                verbose=False
            )[0]

            # ---- end latency timer ----
            end_time = time.perf_counter()

            # Latency in milliseconds
            latency = (end_time - start_time) * 1000
            last_latency = latency
            latencies.append(latency)

            # ---- report every 100 inferences ----
            if len(latencies) >= BATCH_SIZE:

                avg_latency = np.mean(latencies)
                min_latency = np.min(latencies)
                max_latency = np.max(latencies)
                p95_latency = np.percentile(latencies, 95)

                inference_fps = 1000 / avg_latency

                print("\n========== PRUNED ONNX PERFORMANCE ==========")

                print(f"Average Latency : {avg_latency:.2f} ms")
                print(f"Minimum Latency : {min_latency:.2f} ms")
                print(f"Maximum Latency : {max_latency:.2f} ms")
                print(f"P95 Latency     : {p95_latency:.2f} ms")
                print(f"Inference FPS   : {inference_fps:.2f}")

                print("=============================================\n")

                latencies.clear()

            # ---- PPE checking ----
            dets = get_detections(result)
            people = check_people(dets, REQUIRED)

            # ---- UPDATE LEDS BASED ON PPE STATUS ----
            update_leds(people)

            # ---- gate update ----
            h, w = frame.shape[:2]
            mode, missing, n_near = update(people, w, h, time.time())

            if log and mode != "IDLE":
                reason = "; ".join(m for m in missing if m in GATE_REASONS)
                ppe = "; ".join(m for m in missing if m not in GATE_REASONS)

                log.writerow([
                    frame_idx,
                    f"{frame_idx / fps_src:.2f}",
                    mode,
                    n_near,
                    reason,
                    ppe
                ])

        # ---- draw detections and PPE status ----
        draw_detections(
            frame,
            [d for d in dets if d[1] != "person"]
        )

        draw_people(frame, people)
        draw_banner(frame, people)
        draw_gate(frame, mode, people)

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
            last_latency,
            N,
            inferred,
            THRESHOLD,
            count_classes(dets)
        )

        if SHOW and not show(frame):
            break

        frame_idx += 1


except KeyboardInterrupt:
    print("\nDetection stopped by user.")


finally:

    # ---- lock door on exit ----
    lock_door()

    # ---- turn OFF both LEDs on exit ----
    green_led.off()
    red_led.off()

    # ---- final latency report ----
    if latencies:

        avg_latency = np.mean(latencies)

        print("\n========== FINAL LATENCY REPORT ==========")

        print(f"Average Latency : {avg_latency:.2f} ms")
        print(f"Minimum Latency : {np.min(latencies):.2f} ms")
        print(f"Maximum Latency : {np.max(latencies):.2f} ms")
        print(f"P95 Latency     : {np.percentile(latencies, 95):.2f} ms")
        print(f"Inference FPS   : {1000 / avg_latency:.2f}")

        print("===========================================\n")

    # ---- release camera ----
    if use_picam:
        picam.stop()

    else:
        cap.release()

    # ---- close log ----
    if log_file:
        log_file.close()

    # ---- close LEDs and GPIO factory ----
    green_led.close()
    red_led.close()
    gpio_factory.close()

    cv2.destroyAllWindows()

    print("Application closed.")
