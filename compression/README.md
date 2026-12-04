# Compression

Reduces the trained YOLO11s model so it runs faster and smaller on the Raspberry Pi. Two techniques are used, separately and combined.

```
compression/
├── calibration_images/            images for INT8 calibration (not included, from the dataset)
├── pruning/
│   └── pruning-15.ipynb           15% structured pruning + fine-tuning
├── quantization/
│   └── quantize_int8.py           INT8 quantization of the baseline ONNX model
├── combined/
│   └── quantize_pruned_int8.py    INT8 quantization of the pruned model
└── verification/
    ├── verify_int8.py             model validity, inputs/outputs, size
    ├── inspect_quantization.py    quantization operators
    ├── compare_predictions.py     raw FP32 vs INT8 outputs
    ├── compare_detections.py      detected objects, FP32 vs INT8
    └── test_int8_ppe.py           INT8 model with the PPE check
```

## 1. Structured pruning (`pruning/pruning-15.ipynb`)

- Input: the trained baseline `best.pt`
- Method: group-norm structured pruning with the `torch-pruning` library, L2 importance, one pruning step, ratio **0.15**
- The detection head and the attention block (layer 10) are excluded from pruning
- Pruning is done at an input size of 416 × 416
- After pruning, the model is **fine-tuned for up to 100 epochs** (AdamW, learning rate 0.001, cosine schedule, early stopping with patience 30) to recover accuracy
- The fine-tuned model is exported to ONNX at 416 × 416 as `pruned15_finetuned.onnx`

## 2. Static INT8 quantization

Both scripts use ONNX Runtime static quantization with the same settings:

| Setting | Value |
|---|---|
| Format | QDQ |
| Activations | unsigned 8-bit, asymmetric |
| Weights | signed 8-bit, symmetric, per-channel |
| Calibration | MinMax, over the images in `calibration_images/` |
| Quantized operators | `Conv` only |
| Input size | 416 × 416 (letterbox padding, RGB, scaled to 0–1) |

| Script | Input | Output |
|---|---|---|
| `quantization/quantize_int8.py` | `best.onnx` (baseline) | `best_int8.onnx` |
| `combined/quantize_pruned_int8.py` | `pruned15_finetuned.onnx` | `pruned15_finetuned_int8.onnx` |

Each script prints the FP32 and INT8 file sizes and the percentage reduction.

## 3. How to run

Paths are constants at the top of each script. Set them to match your folder layout, then:

```
python quantization/quantize_int8.py
python combined/quantize_pruned_int8.py
```

Requires `onnx`, `onnxruntime`, `opencv-python`, `numpy`. The pruning notebook additionally needs `ultralytics` and `torch-pruning`.

The preprocessing used for calibration must match the preprocessing used at inference on the Pi, otherwise the quantization ranges will be wrong.

## 4. Notes

- Calibration images are taken from the dataset and are not included in this submission.