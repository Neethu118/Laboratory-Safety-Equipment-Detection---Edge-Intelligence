# YOLO11s PPE Detection — INT8 Quantization for Edge Deployment

## 1. Overview

This module implements Post-Training Static INT8 Quantization (PTQ) of the existing YOLO11s-based PPE detection model.

The objective is to reduce the model's storage footprint and prepare it for deployment on an edge device such as the Raspberry Pi 5.

The existing trained model is converted from PyTorch (`.pt`) to FP32 ONNX (`.onnx`) and then quantized to INT8 using ONNX Runtime.

**Current status:** INT8 quantization and ONNX model verification have been completed on the development machine. Raspberry Pi deployment, runtime benchmarking, and formal accuracy evaluation are pending.

### Scope of Work and Codebase Changes

This work focuses on developing an additional, independent quantization workflow around the existing PPE detection model.

- No existing training, detection, or Raspberry Pi implementation has been modified.
- Additional scripts have been developed for ONNX model quantization, verification, inspection, and comparison.
- The original trained PyTorch model is not overwritten during quantization.
- The quantized model is generated as a separate ONNX file.

The current experiment uses the dataset and trained model available locally on the developer's device. It is a preliminary experiment and does not represent the final model trained using the team's completed dataset.

Once the final dataset is prepared and the model is retrained, the ONNX export and INT8 quantization workflow must be executed again using the newly trained model.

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
|---|---|
| 0 | Person |
| 1 | Goggles |
| 2 | Lab coat |
| 3 | Pants |
| 4 | Gloves |
| 5 | Shoes |

---

## 3. Quantization Workflow

The workflow consists of the following stages:

1. Load the existing trained YOLO11s model.
2. Export the model to FP32 ONNX format.
3. Prepare representative calibration images.
4. Apply static INT8 quantization using ONNX Runtime.
5. Verify the quantized model.
6. Inspect quantization operators.
7. Compare FP32 and INT8 model outputs and detections for diagnostic purposes.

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

Calibration images are passed through the FP32 model to observe activation values and estimate suitable quantization parameters, such as scales and zero points.

These parameters are then used during quantization.

In our implementation:

- Original images are used for calibration.
- Ground-truth annotation files are not required by the calibration script.
- The images should represent the conditions and objects expected during deployment.

The current experiment uses 129 locally available original images for calibration.

The calibration dataset should be reviewed and updated when the final dataset becomes available.

### 3.3 Quantization Configuration Used

Our implementation uses the following configuration:

| Parameter | Configuration |
|---|---|
| Quantization method | Post-Training Static Quantization |
| Quantization format | QDQ |
| Activation type | QUInt8 |
| Weight type | QInt8 |
| Calibration method | MinMax |
| Weight quantization | Per-channel |
| Targeted operation type | Conv |
| Execution provider | CPU |

**QDQ (Quantize-Dequantize) format:**

The QDQ representation inserts QuantizeLinear and DequantizeLinear operations around supported operations in the ONNX computational graph.

- `QuantizeLinear`: Converts floating-point values into quantized integer representations.
- `DequantizeLinear`: Converts quantized representations back into floating-point values using the corresponding scale and zero point.

The QDQ representation allows compatible execution providers to identify and optimize quantized operations.

The actual execution behavior depends on the hardware and execution provider.

---

## 4. Additional Scripts Developed

The following scripts have been developed as independent utilities for the quantization workflow.

| Script | Purpose |
|---|---|
| `quantize_int8.py` | Performs static INT8 quantization of the FP32 ONNX model using calibration images. |
| `verify_int8.py` | Checks the FP32 and INT8 ONNX model structures and verifies that the INT8 model can be loaded using ONNX Runtime. |
| `inspect_quantization.py` | Inspects the ONNX computational graph and reports quantization-related operators. |
| `compare_predictions.py` | Runs the FP32 and INT8 ONNX models on the same image and compares their raw output tensors. |
| `compare_detections.py` | Compares the final detections produced by the FP32 and INT8 models, including classes, confidence scores, and bounding boxes. |

These scripts operate on the exported ONNX models. They do not modify the original training or detection implementation.

---

## 5. Running the Quantization Workflow

The following instructions describe how to reproduce the current quantization experiment.

Run the commands from the repository root directory.

### Stage 1: Install Dependencies

Install the required packages using:

```bash
pip install -r requirements.txt
```

Important packages for this workflow:

- `ultralytics`
- `opencv-python`
- `numpy`
- `onnx`
- `onnxruntime`

The current workflow uses CPU execution.

### Stage 2: Export the FP32 ONNX Model

Load the existing trained YOLO11s model and export it to ONNX format.

Run:

```bash
python -c "from ultralytics import YOLO; model = YOLO(r'raspberripi\best.pt'); model.export(format='onnx', imgsz=416, device='cpu', half=False)"
```

This generates:

`raspberripi/best.onnx`

The exported model uses FP32 precision.

### Stage 3: Prepare Calibration Images

Place representative original images in:

`raspberripi/calibration_images/`

The current calibration set contains 129 images.

Calibration images are used to estimate activation ranges during quantization. Ground-truth label files are not required by this calibration script.

The quality and representativeness of the calibration images are important for quantization. The current image set should be reviewed and updated when the final dataset becomes available.

### Stage 4: Perform INT8 Quantization

Run:

```bash
python raspberripi/quantize_int8.py
```

The script:

1. Loads the FP32 ONNX model.
2. Reads the calibration images.
3. Preprocesses the images into the expected model input format.
4. Uses the calibration data to estimate activation ranges.
5. Applies static INT8 quantization using ONNX Runtime.
6. Saves the quantized ONNX model.

The output is:

`raspberripi/best_int8.onnx`

### Stage 5: Verify the Quantized Model

Run:

```bash
python raspberripi/verify_int8.py
```

This script:

- Checks the FP32 and INT8 ONNX model structures.
- Loads the INT8 model using ONNX Runtime.
- Checks the model input and output information.
- Reports the model file sizes.
- Confirms that the INT8 model can be loaded using the CPU execution provider.

### Stage 6: Inspect Quantization Operators

Run:

```bash
python raspberripi/inspect_quantization.py
```

This script inspects the ONNX computational graph and reports the number of operators, including:

- QuantizeLinear
- DequantizeLinear
- Conv
- QLinearConv

This helps inspect how the quantization operations are represented in the exported ONNX model.

### Stage 7: Compare Model Outputs

Run:

```bash
python raspberripi/compare_predictions.py
```

This compares the raw output tensors generated by the FP32 and INT8 ONNX models for the selected image.

Then run:

```bash
python raspberripi/compare_detections.py
```

This compares the final detections produced by the two models, including detected classes, confidence scores, and bounding boxes.

These comparisons are diagnostic checks, not formal accuracy evaluations.

---

## 6. Quantization Results

The following results were obtained using the locally available trained model and calibration images.

| Metric | FP32 ONNX | INT8 ONNX |
|---|---:|---:|
| Model size | 36.09 MB | 9.55 MB |
| Format | FP32 | INT8 QDQ |

**Model file size reduction: 73.53%**

The quantized model is substantially smaller than the original FP32 ONNX model.

Note that this is a reduction in model file size. It does not automatically imply the same reduction in RAM usage or inference time.

These results are preliminary and must be reproduced using the final trained model.

---

## 7. Quantization Operator Inspection

The current INT8 ONNX model contains:

| Operator | Count |
|---|---:|
| QuantizeLinear | 168 |
| DequantizeLinear | 343 |
| Conv | 88 |
| QLinearConv | 0 |

The model uses the QDQ quantization representation. Therefore, the absence of QLinearConv operators is not itself an indication that quantization failed.

The operator counts alone do not establish which operations will execute using integer arithmetic on a particular hardware execution provider.

---

## 8. Repeating Quantization After Final Model Training

Once the team has completed dataset preparation and trained the final YOLO11s model, the quantization workflow must be repeated using the newly trained model.

The existing quantization scripts can be reused, provided that the final model retains the expected input resolution and compatible model input/output structure.

### Step 1: Train the Final Model

Prepare the final cleaned and annotated dataset and train the YOLO11s model using the team's final training configuration.

The final training process should generate a new trained model:

`best.pt`

The training procedure and configuration should follow the team's main model-training implementation.

### Step 2: Place the Final Trained Model

Place the newly trained model at:

`raspberripi/best.pt`

Alternatively, update the model path in the export command if the final model is stored elsewhere.

Keep a backup of the preliminary model if it is still needed for comparison.

### Step 3: Export the Final Model to ONNX

Run:

```bash
python -c "from ultralytics import YOLO; model = YOLO(r'raspberripi\best.pt'); model.export(format='onnx', imgsz=416, device='cpu', half=False)"
```

This generates the new FP32 ONNX model:

`raspberripi/best.onnx`

Make sure this ONNX file corresponds to the newly trained final model.

### Step 4: Prepare the Final Calibration Set

Prepare representative original images from the final dataset and place them in:

`raspberripi/calibration_images/`

The calibration images should cover the different PPE classes, variations in lighting, backgrounds, distances, and other conditions expected during deployment.

Ground-truth labels are not required by the current calibration script.

### Step 5: Run INT8 Quantization Again

Execute:

```bash
python raspberripi/quantize_int8.py
```

The script reads the new FP32 ONNX model and calibration images and generates:

`raspberripi/best_int8.onnx`

The quantization configuration remains the same unless the team deliberately changes it.

### Step 6: Verify and Inspect the New Model

Run:

```bash
python raspberripi/verify_int8.py
python raspberripi/inspect_quantization.py
```

Check that the new model loads successfully and that the quantization operators are present.

### Step 7: Compare FP32 and INT8 Models

Run:

```bash
python raspberripi/compare_predictions.py
python raspberripi/compare_detections.py
```

These scripts provide diagnostic comparisons between the newly exported FP32 model and its INT8 counterpart.

For a meaningful accuracy evaluation, both models must also be evaluated on the same cleaned and labelled validation dataset.

### Step 8: Deploy and Benchmark on Raspberry Pi 5

After verification and accuracy evaluation, deploy the quantized model on the target Raspberry Pi 5.

Measure:

- Inference latency
- Memory consumption
- CPU utilization
- Detection performance
- Overall suitability for real-time edge deployment

**Important:** The current scripts use fixed model paths, an input resolution of 416 × 416, and an expected input name of `images`. If the final model uses a different input resolution, input name, or output structure, the corresponding script configurations and preprocessing must be checked before rerunning the workflow.

---

## 9. Important Limitations and Pending Work

- The current experiment uses the dataset and trained model available locally, not the final team dataset.
- The dataset annotations and detections, particularly for the lab coat class, require further cleaning and validation.
- Current detection comparisons are diagnostic only and must not be treated as evidence of preserved detection accuracy.
- The complete training, ONNX export, and quantization workflow must be repeated after final dataset preparation and model training.
- A formal evaluation using cleaned and correctly labelled validation data is still required.
- No Raspberry Pi inference benchmark has been performed yet.
- Raspberry Pi inference latency, memory consumption, CPU utilization, and compatibility with the target runtime remain to be tested.
- The measured 73.53% reduction refers to ONNX model file size only.

---

## 10. Next Steps

1. Complete dataset annotation and cleaning.
2. Train the final YOLO11s model using the completed dataset.
3. Export the final trained model to FP32 ONNX.
4. Prepare representative calibration images from the final dataset.
5. Repeat static INT8 quantization.
6. Evaluate FP32 and INT8 models on the same cleaned validation set.
7. Compare detection metrics such as precision, recall, and mAP.
8. Deploy the quantized model on Raspberry Pi 5.
9. Measure inference latency, memory usage, and CPU utilization.

---

## Current Outcome

A static INT8 QDQ ONNX model has been generated and successfully loaded using ONNX Runtime on the development machine.

The preliminary experiment achieved approximately **73.53% reduction in ONNX model file size** compared with the FP32 ONNX model.

The quantization workflow and supporting scripts have been developed without modifying the existing training, detection, or Raspberry Pi implementation.

The final model must be retrained using the completed team dataset, and the quantization workflow must then be repeated. Accuracy preservation and edge-device performance have not yet been established.

## INT8 ONNX Integration with the Existing PPE Detection Application

### Overview

The existing PPE detection application was modified to support the quantized INT8 ONNX model instead of the previously used NCNN model.

The objective is to retain the existing application pipeline, including:
- Camera input using Picamera2
- Object detection
- Bounding-box processing
- Person-wise PPE compliance checking
- Violation visualization and HUD
- Optional CSV logging

Only the model-loading and inference backend configuration has been changed.

### Model Configuration

The application uses:

- Model: `best_int8.onnx`
- Input size: 416 × 416
- Execution provider: ONNX Runtime CPUExecutionProvider
- Device: CPU

The model path is resolved relative to the directory containing `main.py`, allowing the application to be launched from different working directories.

### Changes to main.py

The previous implementation automatically exported an NCNN model when the configured model directory was unavailable.

This NCNN-specific export logic was replaced with:
- Validation of the INT8 ONNX model file.
- Loading through `YOLO(MODEL, task="detect")`.
- Path resolution relative to `main.py`.

The existing detection conversion and PPE checking functions were retained.

### Verification Performed

The following tests were completed on Windows:

1. INT8 ONNX model loading through Ultralytics.
2. ONNX Runtime inference using CPUExecutionProvider.
3. Object detection on an original calibration image.
4. Compatibility testing of the `get_detections()` function.
5. Compatibility testing of the existing `check_people()` function.
6. Verification that the updated `main.py` successfully loads the INT8 model.

### Current Limitations

The current tests establish software compatibility on Windows, not deployment performance on Raspberry Pi.

The following tests are still pending:

- INT8 ONNX inference on Raspberry Pi.
- Integration with the existing Picamera2 wide-angle camera.
- Live video detection and PPE visualization.
- Raspberry Pi inference latency and FPS measurements.
- Memory and resource utilization.
- Detection accuracy evaluation using the finalized, corrected dataset.

The current calibration dataset contains annotation issues, particularly for lab coat detections. Therefore, the preliminary detection results should not be interpreted as final model accuracy.

### Next Steps

1. Verify ONNX Runtime compatibility on Raspberry Pi.
2. Test the INT8 model with the existing Picamera2 camera pipeline.
3. Measure inference performance on the target hardware.
4. Compare FP32 and INT8 detection results using the finalized dataset.
5. Evaluate whether additional optimization is required for edge deployment.
