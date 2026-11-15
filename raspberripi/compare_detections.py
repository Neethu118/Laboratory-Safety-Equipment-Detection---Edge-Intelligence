
import os
import cv2
import numpy as np
from ultralytics import YOLO


# --------------------------------------------------
# 1. Paths and configuration
# --------------------------------------------------

FP32_MODEL = "raspberripi/best.onnx"
INT8_MODEL = "raspberripi/best_int8.onnx"

IMAGE_PATH = "raspberripi/calibration_images/M_2.jpeg"

OUTPUT_DIR = "raspberripi/comparison_results"

IMGSZ = 416
CONF = 0.35
IOU = 0.7

CLASS_NAMES = [
    "person",
    "goggles",
    "lab coat",
    "pants",
    "gloves",
    "shoes"
]


# --------------------------------------------------
# 2. Validate input files
# --------------------------------------------------

for path in (FP32_MODEL, INT8_MODEL, IMAGE_PATH):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")

os.makedirs(OUTPUT_DIR, exist_ok=True)


# --------------------------------------------------
# 3. Load models
# --------------------------------------------------

print("Loading FP32 model...")
fp32_model = YOLO(FP32_MODEL, task="detect")

print("Loading INT8 model...")
int8_model = YOLO(INT8_MODEL, task="detect")


# --------------------------------------------------
# 4. Run inference
# --------------------------------------------------

print("\nRunning FP32 inference...")

fp32_result = fp32_model.predict(
    source=IMAGE_PATH,
    imgsz=IMGSZ,
    conf=CONF,
    iou=IOU,
    device="cpu",
    verbose=False
)[0]

print("Running INT8 inference...")

int8_result = int8_model.predict(
    source=IMAGE_PATH,
    imgsz=IMGSZ,
    conf=CONF,
    iou=IOU,
    device="cpu",
    verbose=False
)[0]


# --------------------------------------------------
# 5. Extract detections
# --------------------------------------------------

def extract_detections(result):

    detections = []

    for box in result.boxes:

        class_id = int(box.cls.item())

        detections.append({
            "class_id": class_id,
            "class_name": result.names[class_id],
            "confidence": float(box.conf.item()),
            "xyxy": box.xyxy[0].cpu().numpy()
        })

    return detections


fp32_dets = extract_detections(fp32_result)
int8_dets = extract_detections(int8_result)


# --------------------------------------------------
# 6. Print detections
# --------------------------------------------------

def print_detections(title, detections):

    print(f"\n{title}")
    print("-" * 65)

    if not detections:
        print("No detections")
        return

    for i, det in enumerate(detections, 1):

        print(
            f"{i}. {det['class_name']:12s} "
            f"Confidence: {det['confidence']:.4f} "
            f"Box: {np.round(det['xyxy'], 2)}"
        )


print_detections("FP32 DETECTIONS", fp32_dets)
print_detections("INT8 DETECTIONS", int8_dets)


# --------------------------------------------------
# 7. Compare class counts
# --------------------------------------------------

def class_counts(detections):

    counts = {name: 0 for name in CLASS_NAMES}

    for det in detections:
        name = det["class_name"]
        counts[name] = counts.get(name, 0) + 1

    return counts


fp32_counts = class_counts(fp32_dets)
int8_counts = class_counts(int8_dets)

print("\nCLASS COUNT COMPARISON")
print("-" * 65)

for name in CLASS_NAMES:

    print(
        f"{name:12s} "
        f"FP32: {fp32_counts[name]:2d} | "
        f"INT8: {int8_counts[name]:2d}"
    )


# --------------------------------------------------
# 8. Save detection images
# --------------------------------------------------

fp32_output = os.path.join(
    OUTPUT_DIR, "fp32_detection.jpg"
)

int8_output = os.path.join(
    OUTPUT_DIR, "int8_detection.jpg"
)

fp32_result.save(filename=fp32_output)
int8_result.save(filename=int8_output)

print("\nComparison images saved:")
print(fp32_output)
print(int8_output)

print("\nDetection comparison completed!")
print("Note: This is a qualitative comparison,")
print("not a quantitative accuracy evaluation.")
