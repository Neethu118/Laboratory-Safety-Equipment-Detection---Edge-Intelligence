
import os
import onnx
from collections import Counter


# --------------------------------------------------
# 1. Model path
# --------------------------------------------------

MODEL_PATH = "raspberripi/best_int8.onnx"


# --------------------------------------------------
# 2. Load ONNX model
# --------------------------------------------------

if not os.path.isfile(MODEL_PATH):
    raise FileNotFoundError(
        f"INT8 model not found: {MODEL_PATH}"
    )

model = onnx.load(MODEL_PATH)


# --------------------------------------------------
# 3. Count ONNX operators
# --------------------------------------------------

op_counts = Counter(
    node.op_type for node in model.graph.node
)

print("ONNX operator counts:\n")

for op, count in sorted(op_counts.items()):
    print(f"{op}: {count}")


# --------------------------------------------------
# 4. Inspect quantization operators
# --------------------------------------------------

quantization_ops = [
    "QuantizeLinear",
    "DequantizeLinear",
    "QLinearConv",
    "Conv"
]

print("\nQuantization-related operators:")
print("-" * 40)

for op in quantization_ops:
    print(f"{op}: {op_counts.get(op, 0)}")

total_quant_ops = (
    op_counts.get("QuantizeLinear", 0)
    + op_counts.get("DequantizeLinear", 0)
)

print(f"\nTotal Q/DQ operators: {total_quant_ops}")


# --------------------------------------------------
# 5. Summary
# --------------------------------------------------

print("\nQuantization inspection completed!")
