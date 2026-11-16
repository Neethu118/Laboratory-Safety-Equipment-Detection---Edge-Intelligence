# YOLO11s PPE Detection — INT8 Quantization for Edge Deployment

## 1. Overview

This module implements Post-Training Static INT8 Quantization (PTQ) of the YOLO11s-based PPE detection model.

The objective is to reduce the model's storage footprint and prepare it for deployment on an edge device such as the Raspberry Pi 5.

The trained PyTorch model (`.pt`) is exported to FP32 ONNX (`.onnx`) and then quantized to INT8 using ONNX Runtime.

**Current status:** The final model has been exported, statically quantized, verified, and integrated into the existing PPE detection application. Windows-side model and application compatibility tests have been completed. Raspberry Pi deployment, live camera testing, runtime benchmarking, and formal accuracy evaluation remain pending.

### Scope of Work and Codebase Changes

This work adds an independent quantization workflow and integrates the resulting INT8 ONNX model into the existing PPE detection application.

- The existing training workflow is not modified.
- Additional scripts perform ONNX export support, quantization, verification, graph inspection, and FP32/INT8 comparison.
- The original trained PyTorch checkpoint is retained separately from the exported and quantized ONNX files.
- The existing PPE application pipeline is retained, while its model-loading configuration is updated to use the INT8 ONNX model.
- Raspberry Pi hardware performance has not yet been measured.

---

## 2. Model Information

- Model: YOLO11s
- Task: Object detection
- Input image size: 416 × 416
- Input tensor: `[1, 3, 416, 416]`
- Input data type: FP32
- Output tensor: `[1, 10, 3549]`

### Detection Classes

| Class ID | Class name |
|---:|---|
| 0 | Person |
| 1 | Goggles |
| 2 | Lab coat |
| 3 | Pants |
| 4 | Gloves |
| 5 | Shoes |

---

## 3. Quantization Workflow

The workflow consists of the following stages:

1. Load the final trained YOLO11s model.
2. Export the model to FP32 ONNX format.
3. Prepare representative calibration images.
4. Apply static INT8 quantization using ONNX Runtime.
5. Verify the quantized model.
6. Inspect quantization operators.
7. Compare FP32 and INT8 model outputs and detections for diagnostic purposes.
8. Integrate the INT8 ONNX model into the PPE detection application.

### 3.1 What is Post-Training Static INT8 Quantization?

Post-Training Quantization (PTQ) converts a model that has already been trained using floating-point arithmetic into a quantized model.

In this project, we use **Post-Training Static Quantization**.

The basic idea is to represent floating-point values using lower-precision integer values. This can reduce model storage requirements and may improve inference efficiency on compatible hardware.

A floating-point value \(x\) can be represented approximately using an integer value \(q\):

\[
q = \operatorname{clip}\left(
\operatorname{round}\left(\frac{x}{s}\right)+z
\right)
\]

Where:

- \(x\): Original floating-point value.
- \(q\): Quantized integer value.
- \(s\): Scale factor.
- \(z\): Zero point.

The scale and zero point determine how floating-point values are mapped to integer values.

### 3.2 Why Are Calibration Images Required?

In static quantization, the activation ranges are estimated before inference.

Calibration images are passed through the FP32 model to observe activation values and estimate suitable quantization parameters, such as scales and zero points. These parameters are then used during quantization.

In our implementation:

- Original images are used for calibration.
- Ground-truth annotation files are not required by the calibration script.
- Images should represent the conditions and objects expected during deployment.

The final quantization run used **257 original images** from the available dataset.

### 3.3 Quantization Configuration Used

| Parameter | Configuration |
|---|---|
| Quantization method | Post-Training Static Quantization |
| Quantization format | QDQ |
| Activation type | QUInt8 |
| Weight type | QInt8 |
| Calibration method | MinMax |
| Weight quantization | Per-channel |
| Targeted operation type | Conv |
| Execution provider used for verification | CPU |

**QDQ (Quantize-Dequantize) format:**

The QDQ representation inserts QuantizeLinear and DequantizeLinear operations around supported operations in the ONNX computational graph.

- `QuantizeLinear`: Converts floating-point values into quantized integer representations.
- `DequantizeLinear`: Converts quantized representations back into floating-point values using the corresponding scale and zero point.

The actual execution behavior depends on the hardware and execution provider. The presence of QDQ nodes alone does not establish that every convolution will execute using integer arithmetic on the target device.

---

## 4. Additional Scripts Developed

The following scripts support the quantization workflow.

| Script | Purpose |
|---|---|
| `quantize_int8.py` | Performs static INT8 quantization of the FP32 ONNX model using calibration images. |
| `verify_int8.py` | Checks the FP32 and INT8 ONNX model structures and verifies that the INT8 model can be loaded using ONNX Runtime. |
| `inspect_quantization.py` | Inspects the ONNX computational graph and reports quantization-related operators. |
| `compare_predictions.py` | Runs the FP32 and INT8 ONNX models on the same image and compares their raw output tensors. |
| `compare_detections.py` | Compares final detections from the FP32 and INT8 models, including classes, confidence scores, and bounding boxes. |
| `test_int8_ppe.py` | Tests INT8 model inference and compatibility with the existing PPE checking function. |

These scripts operate on the exported ONNX models. They do not modify the model training procedure.

---

## 5. Running the Quantization Workflow

Run the commands from the repository root directory.

### Stage 1: Install Dependencies

Install the required packages using:

```bash
pip install -r requirements.txt
```

Important packages for this workflow include:

- `ultralytics`
- `opencv-python`
- `numpy`
- `onnx`
- `onnxruntime`

The current workflow uses CPU execution.

### Stage 2: Export the Final FP32 ONNX Model

The final trained checkpoint is located at:

`raspberripi/best.pt`

Export it using:

```bash
python -c "from ultralytics import YOLO; model = YOLO(r'raspberripi\best.pt'); model.export(format='onnx', imgsz=416, device='cpu', half=False)"
```

This generates:

`raspberripi/best.onnx`

The exported model uses FP32 precision.

### Stage 3: Prepare Calibration Images

Place representative original images in:

`raspberripi/calibration_images/`

The final calibration set used for this experiment contains **257 images**.

Calibration images are used to estimate activation ranges during quantization. Ground-truth label files are not required by the current calibration script.

### Stage 4: Perform INT8 Quantization

Run:

```bash
python raspberripi/quantize_int8.py
```

The script loads the FP32 ONNX model, preprocesses the calibration images, estimates activation ranges, applies static INT8 quantization, and saves:

`raspberripi/best_int8.onnx`

### Stage 5: Verify the Quantized Model

Run:

```bash
python raspberripi/verify_int8.py
```

This script checks the FP32 and INT8 ONNX model structures, loads the INT8 model using ONNX Runtime, checks model input/output information, and reports model file sizes.

### Stage 6: Inspect Quantization Operators

Run:

```bash
python raspberripi/inspect_quantization.py
```

This script inspects the ONNX computational graph and reports operators such as:

- `QuantizeLinear`
- `DequantizeLinear`
- `Conv`
- `QLinearConv`

### Stage 7: Compare Model Outputs

Run:

```bash
python raspberripi/compare_predictions.py
python raspberripi/compare_detections.py
```

The first script compares raw output tensors. The second compares final detections, including classes, confidence scores, and bounding boxes.

These comparisons are diagnostic checks, not formal accuracy evaluations.

---

## 6. Final Quantization Results

The final trained YOLO11s checkpoint was exported to FP32 ONNX and quantized using the 257-image calibration set.

| Metric | FP32 ONNX | INT8 ONNX |
|---|---:|---:|
| Model size | 36.09 MB | 9.55 MB |
| Format | FP32 | INT8 QDQ |

**ONNX model file size reduction: 73.53%**

This is a reduction in model file size. It does not automatically imply the same reduction in RAM usage or inference time.

### 6.1 Model Verification

The verification script reported:

- FP32 ONNX structure: Valid
- INT8 ONNX structure: Valid
- INT8 model loaded successfully using ONNX Runtime
- Execution provider: `CPUExecutionProvider`
- Input: `images`, shape `[1, 3, 416, 416]`, type `tensor(float)`
- Output: `output0`, shape `[1, 10, 3549]`, type `tensor(float)`

The final model therefore retains the expected input and output structure used by the quantization and application workflow.

### 6.2 Quantization Operator Inspection

The final INT8 ONNX model contains the following reported operator counts:

| Operator | Count |
|---|---:|
| QuantizeLinear | 168 |
| DequantizeLinear | 343 |
| Conv | 88 |
| QLinearConv | 0 |

The model uses the QDQ quantization representation. Therefore, the absence of `QLinearConv` operators is not itself an indication that quantization failed.

The operator counts alone do not establish which operations will execute using integer arithmetic on a particular hardware execution provider.

### 6.3 FP32 and INT8 Output Comparison

Both models were run on the same input image.

| Diagnostic | Result |
|---|---:|
| FP32 output shape | `[1, 10, 3549]` |
| INT8 output shape | `[1, 10, 3549]` |
| Mean absolute difference between raw outputs | 4.5568147 |
| Maximum absolute difference between raw outputs | 278.95517 |

These values describe differences between raw output tensors. They are not accuracy metrics and should not be interpreted independently of the model's post-processing.

### 6.4 Detection Comparison

The FP32 and INT8 models produced the same class counts on the selected comparison image:

| Class | FP32 detections | INT8 detections |
|---|---:|---:|
| Person | 1 | 1 |
| Goggles | 1 | 1 |
| Lab coat | 1 | 1 |
| Pants | 1 | 1 |
| Gloves | 2 | 2 |
| Shoes | 2 | 2 |

The confidence scores and bounding boxes differed between the two models. The comparison is qualitative and limited to the selected image; it does not establish that detection accuracy is preserved across the dataset.

Comparison images are saved in:

- `raspberripi/comparison_results/fp32_detection.jpg`
- `raspberripi/comparison_results/int8_detection.jpg`

---

## 7. INT8 ONNX Integration with the Existing PPE Detection Application

### 7.1 Overview

The existing PPE detection application was updated to support the quantized INT8 ONNX model instead of the previously used NCNN model.

The objective is to retain the existing application pipeline, including:

- Camera input using Picamera2
- Object detection
- Bounding-box processing
- Person-wise PPE compliance checking
- Violation visualization and HUD
- Optional CSV logging

The model-loading and inference backend configuration was changed while retaining the existing detection and PPE-checking logic.

### 7.2 Model Configuration

The application is configured to use:

- Model: `best_int8.onnx`
- Input size: 416 × 416
- Execution provider: ONNX Runtime `CPUExecutionProvider`
- Device: CPU

The model path is resolved relative to the directory containing `main.py`, allowing the application to be launched from different working directories.

### 7.3 Changes to `main.py`

The previous implementation used NCNN-specific export logic. This was replaced with:

- Validation of the INT8 ONNX model file.
- Loading through `YOLO(MODEL, task="detect")`.
- Model path resolution relative to `main.py`.

The existing detection conversion and PPE checking functions were retained.

### 7.4 Verification Performed on Windows

The following tests were completed on the development machine:

1. INT8 ONNX model loading through Ultralytics.
2. ONNX Runtime inference using `CPUExecutionProvider`.
3. Object detection on an original calibration image.
4. Compatibility testing of the detection conversion function.
5. Compatibility testing of the existing `check_people()` function.
6. Verification that the updated application loads the INT8 model.
7. Execution of the INT8 PPE integration test script.

The model loaded successfully before the application reached the camera initialization stage. The Windows environment does not provide the Raspberry Pi `picamera2` module, so this does not constitute a live camera test.

### 7.5 Current Limitations

Windows-side tests establish model and software compatibility on the development machine, not deployment performance on Raspberry Pi.

The following tests remain pending:

- INT8 ONNX inference on Raspberry Pi.
- Integration with the existing Picamera2 wide-angle camera.
- Live video detection and PPE visualization.
- Raspberry Pi inference latency and FPS measurements.
- Memory and resource utilization.
- Detection accuracy evaluation using the finalized, corrected validation dataset.

---

## 8. Raspberry Pi Deployment

The application is configured to use the INT8 ONNX model with CPU execution and the existing Picamera2 camera pipeline.

The runtime deployment should include the application source files and their local dependencies, the configuration file, and `best_int8.onnx`. The calibration images, comparison images, training checkpoint, and quantization scripts are not required for normal application inference.

The model file must be placed at the path expected by the application configuration. With the current relative-path setup, `best_int8.onnx` should be in the same application directory as `main.py`.

The Raspberry Pi environment must provide compatible versions of Python, Ultralytics, ONNX Runtime, OpenCV, NumPy, and Picamera2. The exact installation procedure should be selected based on the Raspberry Pi OS version, architecture, and Python version.

After deployment, test the existing camera pipeline and measure:

- Inference latency
- Frames per second (FPS)
- Memory consumption
- CPU utilization
- Detection and PPE-checking behavior

No Raspberry Pi hardware benchmark or live camera validation has been completed yet.

---

## 9. Important Limitations and Pending Work

- The final checkpoint has been quantized using 257 original calibration images.
- The reported 73.53% reduction refers to ONNX model file size only.
- Raw output differences and a single-image detection comparison are diagnostic checks, not formal accuracy evaluation.
- A formal evaluation using a cleaned and correctly labelled validation dataset is still required.
- The QDQ graph inspection does not by itself prove that all convolution operations execute as integer operations on Raspberry Pi.
- Windows-side model and application compatibility tests have been completed, but Raspberry Pi runtime compatibility remains to be tested.
- Live Picamera2 integration, inference latency, FPS, memory consumption, and CPU utilization on the target device remain pending.

---

## 10. Next Steps

1. Transfer the application files, configuration, and `best_int8.onnx` to the Raspberry Pi.
2. Confirm the Raspberry Pi OS, architecture, and Python environment.
3. Install compatible runtime dependencies, including Picamera2 and ONNX Runtime.
4. Test INT8 inference using the existing Picamera2 camera pipeline.
5. Verify live detection, PPE compliance checking, and visualization.
6. Evaluate FP32 and INT8 models on the same cleaned validation dataset.
7. Compare precision, recall, and mAP.
8. Measure inference latency, FPS, memory usage, and CPU utilization.
9. Determine whether additional optimization is required for edge deployment.

---

## Current Outcome

The final YOLO11s model has been exported to FP32 ONNX and quantized using Post-Training Static INT8 Quantization with the QDQ format. The final calibration run used 257 original images.

The FP32 ONNX model is 36.09 MB, while the INT8 ONNX model is 9.55 MB, corresponding to a 73.53% reduction in model file size.

The final INT8 model has been verified and loaded successfully using ONNX Runtime on the development machine. Its input and output shapes match the expected application interface. FP32/INT8 raw outputs and detections have also been compared for diagnostic purposes.

The existing PPE detection application has been updated to load the INT8 ONNX model, and Windows-side model and application compatibility tests have been completed.

**Raspberry Pi deployment, live camera integration, hardware benchmarking, and formal accuracy evaluation remain the next major validation steps.**
