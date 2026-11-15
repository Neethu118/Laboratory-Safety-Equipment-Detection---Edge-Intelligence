
import os
import glob
from ultralytics import YOLO
from ppe_check import check_people

# Model and image paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "best_int8.onnx")
IMAGE_DIR = os.path.join(BASE_DIR, "calibration_images")

# Same settings as config.txt
THRESHOLD = 0.5

CLASS_THRESHOLD = {
    "goggles": 0.35,
    "gloves": 0.35,
    "shoes": 0.35
}

REQUIRED = {
    "pants": 1,
    "goggles": 1,
    "lab coat": 1,
    "gloves": 2,
    "shoes": 2
}

# Convert Ultralytics results into the format expected by PPE logic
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


# Select an original calibration image
extensions = ("*.jpg", "*.jpeg", "*.png")
images = []

for ext in extensions:
    images.extend(glob.glob(os.path.join(IMAGE_DIR, ext)))

if not images:
    raise FileNotFoundError("No images found in calibration_images")

image_path = sorted(images)[0]

print("Testing image:", image_path)

# Load INT8 model
model = YOLO(MODEL_PATH, task="detect")

# Run inference
result = model.predict(
    source=image_path,
    imgsz=416,
    conf=min([THRESHOLD, *CLASS_THRESHOLD.values()]),
    device="cpu",
    verbose=False
)[0]

# Extract detections
dets = get_detections(result)

print("\nDetected objects:")
for det in dets:
    print(det)

# Run existing PPE checking logic
people = check_people(dets, REQUIRED)

print("\nPPE checking output:")
print(people)

print("\nINT8 PPE pipeline test completed.")
