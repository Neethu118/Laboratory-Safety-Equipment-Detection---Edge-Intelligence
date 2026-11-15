
import os
import cv2
import numpy as np
import onnxruntime as ort


# --------------------------------------------------
# 1. Model paths and configuration
# --------------------------------------------------

FP32_MODEL = "raspberripi/best.onnx"
INT8_MODEL = "raspberripi/best_int8.onnx"

IMAGE_PATH = "raspberripi/calibration_images/M_2.jpeg"

IMAGE_SIZE = 416
INPUT_NAME = "images"


# --------------------------------------------------
# 2. Image preprocessing
# --------------------------------------------------

def preprocess(image_path):

    image = cv2.imread(image_path)

    if image is None:
        raise FileNotFoundError(
            f"Cannot read image: {image_path}"
        )

    h, w = image.shape[:2]

    # Maintain aspect ratio
    scale = min(IMAGE_SIZE / h, IMAGE_SIZE / w)

    new_w = round(w * scale)
    new_h = round(h * scale)

    resized = cv2.resize(
        image,
        (new_w, new_h),
        interpolation=cv2.INTER_LINEAR
    )

    # Calculate padding
    dw = (IMAGE_SIZE - new_w) / 2
    dh = (IMAGE_SIZE - new_h) / 2

    left = round(dw - 0.1)
    right = round(dw + 0.1)
    top = round(dh - 0.1)
    bottom = round(dh + 0.1)

    # Apply padding
    canvas = cv2.copyMakeBorder(
        resized,
        top, bottom, left, right,
        cv2.BORDER_CONSTANT,
        value=(114, 114, 114)
    )

    # BGR -> RGB
    canvas = cv2.cvtColor(
        canvas,
        cv2.COLOR_BGR2RGB
    )

    # Normalize to [0, 1]
    canvas = canvas.astype(np.float32) / 255.0

    # HWC -> CHW and add batch dimension
    return np.transpose(canvas, (2, 0, 1))[None, ...]


# --------------------------------------------------
# 3. Validate input files
# --------------------------------------------------

for path in (FP32_MODEL, INT8_MODEL, IMAGE_PATH):

    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")


# --------------------------------------------------
# 4. Load image
# --------------------------------------------------

input_tensor = preprocess(IMAGE_PATH)

print("Input tensor shape:", input_tensor.shape)


# --------------------------------------------------
# 5. Load ONNX Runtime sessions
# --------------------------------------------------

print("\nLoading FP32 model...")

fp32_session = ort.InferenceSession(
    FP32_MODEL,
    providers=["CPUExecutionProvider"]
)

print("Loading INT8 model...")

int8_session = ort.InferenceSession(
    INT8_MODEL,
    providers=["CPUExecutionProvider"]
)


# Check input compatibility
fp32_input = fp32_session.get_inputs()[0]
int8_input = int8_session.get_inputs()[0]

if fp32_input.name != int8_input.name:
    raise ValueError("Model input names do not match!")

if fp32_input.shape != int8_input.shape:
    raise ValueError("Model input shapes do not match!")

if fp32_input.type != int8_input.type:
    raise ValueError("Model input types do not match!")

if fp32_input.name != INPUT_NAME:
    raise ValueError(
        f"Expected input '{INPUT_NAME}', "
        f"found '{fp32_input.name}'"
    )


# --------------------------------------------------
# 6. Run inference
# --------------------------------------------------

print("\nRunning FP32 inference...")

fp32_output = fp32_session.run(
    None,
    {fp32_input.name: input_tensor}
)[0]

print("Running INT8 inference...")

int8_output = int8_session.run(
    None,
    {int8_input.name: input_tensor}
)[0]


# --------------------------------------------------
# 7. Compare raw model outputs
# --------------------------------------------------

if fp32_output.shape != int8_output.shape:
    raise ValueError("Model output shapes do not match!")

difference = np.abs(fp32_output - int8_output)

print("\nRAW OUTPUT COMPARISON")
print("-" * 45)

print("FP32 output shape:", fp32_output.shape)
print("INT8 output shape:", int8_output.shape)

print("\nOutput statistics:")

print(
    "Mean absolute difference:",
    np.mean(difference)
)

print(
    "Maximum absolute difference:",
    np.max(difference)
)

print(
    "FP32 mean:",
    np.mean(fp32_output)
)

print(
    "INT8 mean:",
    np.mean(int8_output)
)

print("\nRaw prediction comparison completed!")
print("Note: These statistics are not accuracy metrics.")
