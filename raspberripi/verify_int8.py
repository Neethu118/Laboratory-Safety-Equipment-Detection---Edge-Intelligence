
import os
import onnx
import onnxruntime as ort


# --------------------------------------------------
# 1. Model paths
# --------------------------------------------------

FP32_MODEL = "raspberripi/best.onnx"
INT8_MODEL = "raspberripi/best_int8.onnx"


# --------------------------------------------------
# 2. Check model files
# --------------------------------------------------

for model_path in (FP32_MODEL, INT8_MODEL):

    if not os.path.isfile(model_path):
        raise FileNotFoundError(
            f"Model file not found: {model_path}"
        )


# --------------------------------------------------
# 3. Verify ONNX structure
# --------------------------------------------------

print("Checking ONNX model structures...\n")

for name, model_path in [
    ("FP32", FP32_MODEL),
    ("INT8", INT8_MODEL)
]:

    model = onnx.load(model_path)
    onnx.checker.check_model(model)

    print(f"{name} ONNX structure: Valid")


# --------------------------------------------------
# 4. Load INT8 model using ONNX Runtime
# --------------------------------------------------

print("\nLoading INT8 model using ONNX Runtime...")

session = ort.InferenceSession(
    INT8_MODEL,
    providers=["CPUExecutionProvider"]
)

print("INT8 model loaded successfully!")

print("\nExecution providers:")
print(session.get_providers())


# --------------------------------------------------
# 5. Display input details
# --------------------------------------------------

print("\nInput details:")

for inp in session.get_inputs():
    print(
        f"Name: {inp.name} | "
        f"Shape: {inp.shape} | "
        f"Type: {inp.type}"
    )


# --------------------------------------------------
# 6. Display output details
# --------------------------------------------------

print("\nOutput details:")

for out in session.get_outputs():
    print(
        f"Name: {out.name} | "
        f"Shape: {out.shape} | "
        f"Type: {out.type}"
    )


# --------------------------------------------------
# 7. Compare model sizes
# --------------------------------------------------

fp32_size = os.path.getsize(FP32_MODEL) / (1024 * 1024)
int8_size = os.path.getsize(INT8_MODEL) / (1024 * 1024)

reduction = (1 - int8_size / fp32_size) * 100

print("\nModel size comparison")
print("-" * 40)

print(f"FP32 size: {fp32_size:.2f} MB")
print(f"INT8 size: {int8_size:.2f} MB")
print(f"Size reduction: {reduction:.2f}%")


print("\nINT8 verification completed!")
