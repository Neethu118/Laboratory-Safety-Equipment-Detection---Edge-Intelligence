import os
import glob
import cv2
import numpy as np

from onnxruntime.quantization import (
    quantize_static,
    CalibrationDataReader,
    QuantFormat,
    QuantType,
    CalibrationMethod
)


# --------------------------------------------------
# 1. Paths and configuration
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Fine-tuned pruned FP32 ONNX model
ONNX_MODEL = os.path.join(
    BASE_DIR, "pruned10_finetuned.onnx"
)

# Combined pruned + INT8 output
OUTPUT_MODEL = os.path.join(
    BASE_DIR, "pruned15_finetuned_int8.onnx"
)

# Existing calibration dataset
IMAGE_DIR = os.path.join(
    BASE_DIR, "calibration_images"
)

IMAGE_SIZE = 416
INPUT_NAME = "images"


# --------------------------------------------------
# 2. Image preprocessing
# --------------------------------------------------

def preprocess_image(image_path):

    image = cv2.imread(image_path)

    if image is None:
        raise ValueError(
            f"Could not read image: {image_path}"
        )

    h, w = image.shape[:2]

    # Maintain aspect ratio
    scale = min(IMAGE_SIZE / h, IMAGE_SIZE / w)

    new_w = round(w * scale)
    new_h = round(h * scale)

    image = cv2.resize(
        image,
        (new_w, new_h),
        interpolation=cv2.INTER_LINEAR
    )

    # Padding to obtain 416 x 416
    dw = (IMAGE_SIZE - new_w) / 2
    dh = (IMAGE_SIZE - new_h) / 2

    left = round(dw - 0.1)
    right = round(dw + 0.1)
    top = round(dh - 0.1)
    bottom = round(dh + 0.1)

    image = cv2.copyMakeBorder(
        image,
        top, bottom, left, right,
        cv2.BORDER_CONSTANT,
        value=(114, 114, 114)
    )

    # BGR -> RGB
    image = cv2.cvtColor(
        image,
        cv2.COLOR_BGR2RGB
    )

    # HWC -> CHW
    image = image.transpose(2, 0, 1)

    # Normalize to [0, 1]
    image = image.astype(np.float32) / 255.0

    # Add batch dimension
    return np.expand_dims(image, axis=0)


# --------------------------------------------------
# 3. Calibration data reader
# --------------------------------------------------

class PPECalibrationReader(CalibrationDataReader):

    def __init__(self, image_paths):
        self.image_paths = image_paths
        self.index = 0

    def get_next(self):

        if self.index >= len(self.image_paths):
            return None

        image_path = self.image_paths[self.index]
        self.index += 1

        image = preprocess_image(image_path)

        return {INPUT_NAME: image}

    def rewind(self):
        self.index = 0


# --------------------------------------------------
# 4. Validate paths and collect calibration images
# --------------------------------------------------

if not os.path.isfile(ONNX_MODEL):
    raise FileNotFoundError(
        f"Pruned ONNX model not found: {ONNX_MODEL}"
    )

if not os.path.isdir(IMAGE_DIR):
    raise FileNotFoundError(
        f"Calibration directory not found: {IMAGE_DIR}"
    )

os.makedirs(
    os.path.dirname(OUTPUT_MODEL),
    exist_ok=True
)

image_paths = []

for extension in (
    "*.jpg", "*.jpeg", "*.png",
    "*.JPG", "*.JPEG", "*.PNG"
):

    image_paths.extend(
        glob.glob(
            os.path.join(IMAGE_DIR, extension)
        )
    )

image_paths = sorted(set(image_paths))

if not image_paths:
    raise RuntimeError(
        "No calibration images found!"
    )

print("Pruned FP32 model:", ONNX_MODEL)
print("Output INT8 model:", OUTPUT_MODEL)
print("Number of calibration images:", len(image_paths))

reader = PPECalibrationReader(image_paths)


# --------------------------------------------------
# 5. Static INT8 quantization
# --------------------------------------------------

print("\nStarting static INT8 quantization...")

quantize_static(
    model_input=ONNX_MODEL,
    model_output=OUTPUT_MODEL,
    calibration_data_reader=reader,

    quant_format=QuantFormat.QDQ,

    activation_type=QuantType.QUInt8,
    weight_type=QuantType.QInt8,

    calibrate_method=CalibrationMethod.MinMax,

    per_channel=True,

    op_types_to_quantize=["Conv"],

    extra_options={
        "ActivationSymmetric": False,
        "WeightSymmetric": True
    }
)


# --------------------------------------------------
# 6. Report model sizes
# --------------------------------------------------

fp32_size = (
    os.path.getsize(ONNX_MODEL) / (1024 * 1024)
)

int8_size = (
    os.path.getsize(OUTPUT_MODEL) / (1024 * 1024)
)

reduction = (
    (1 - int8_size / fp32_size) * 100
)

print("\nINT8 quantization completed!")

print("Saved model:", OUTPUT_MODEL)

print(f"\nPruned FP32 ONNX size: {fp32_size:.2f} MB")
print(f"Pruned INT8 ONNX size: {int8_size:.2f} MB")
print(f"Size reduction: {reduction:.2f}%")