# Lab Safety PPE Detection

Course project for **Edge Intelligence and Automation**.
Team: _Neethu D, Muskan Kumari, Lizbeth Ann Benoy, Ananya Panda_

A camera watches the entry to a lab and checks, in real time, whether the person standing there is wearing the required protective equipment. A compact fine-tuned YOLO11s detector runs entirely on a Raspberry Pi. A green LED lights when the person is compliant, a red LED when something is missing, and a simulated door lock opens only after the person has been compliant for a short, steady period.

---

## 1. What the system does

**Detected classes (6):** `person`, `goggles`, `lab coat`, `pants`, `gloves`, `shoes`

**Required per person:** 1 lab coat, 1 pants, 1 goggles, 2 gloves, 2 shoes.

**Decision flow on the device**

1. The Pi camera captures a frame and the model runs on every 5th frame.
2. Each detected item is assigned to the smallest person box that contains its centre.
3. Item counts per person are compared with the requirement above.
4. LEDs: green = everyone in view is compliant, red = at least one person is missing items, both off = nobody in view.
5. Gate logic: exactly one person, full body visible, and compliant across a sliding window of recent inferences. When satisfied, the door is "unlocked" for 5 seconds. The door itself is simulated (messages are printed); the LEDs are the only real hardware output.

---

## 2. Repository layout

```
edge-intelligence-project/
├── README.md                  this file
├── requirements.txt           training and compression dependencies
├── training/
│   └── train-script.ipynb     baseline training (transfer learning)
├── compression/               see compression/README.md
│   ├── pruning/               structured pruning + fine-tuning
│   ├── quantization/          INT8 quantization of the baseline
│   ├── combined/              INT8 quantization of the pruned model
│   └── verification/          model checks and prediction comparisons
├── models.zip                 trained and compressed models
├── deployment/                code that runs on the Pi, see deployment/README.md
└── results/                   training output (curves, confusion matrices, results.csv)
```

Details: [compression](compression/README.md) · [deployment](deployment/README.md)

---

## 3. Dataset

The dataset is **not included** in this submission. The images show people, and we are withholding it to protect their privacy.

- Custom lab-safety detection dataset, labelled in YOLO format for the six classes above
- 325 images: **260 train / 65 validation**
- Expected layout:

```
dataset_split/
├── data.yaml
├── images/{train,val}/
└── labels/{train,val}/
```

`data.yaml` lists the six class names in the order given in section 1.

---

## 4. Baseline model

- Architecture: **YOLO11s**, fine-tuned from pretrained weights (transfer learning)
- Framework: Ultralytics
- Training script: `training/train-script.ipynb`
- Full training output (PR / P / R / F1 curves, confusion matrices, loss curves, `results.csv`) is in `results/`

**Training configuration**

| Setting | Value |
|---|---|
| Epochs | 300 (early stopping patience 50) |
| Image size | 960 × 960 |
| Batch size | 8 |
| Optimizer | AdamW |
| Initial learning rate / final factor | 0.001 / 0.01 |
| Weight decay | 0.0005 |
| Warmup epochs | 3 |
| Frozen layers | 10 |
| Seed | 0 |

**Validation results (65 images)**

| Class | AP@50 |
|---|---|
| person | 0.985 |
| goggles | 0.946 |
| lab coat | 0.987 |
| pants | 0.991 |
| gloves | 0.995 |
| shoes | 0.961 |
| **All classes (mAP@50)** | **0.978** |

The best all-class F1 is about 0.97 at a confidence of 0.63. Goggles and shoes are the weakest classes, which is also visible in the confusion matrix, where they have the most false positives against background.

---

## 5. Model compression

Two techniques were applied to fit the model to the Raspberry Pi, separately and combined. Details are in [compression/README.md](compression/README.md).

| Variant | Method | File | Size (KB) |
|---|---|---|---|
| Baseline | none (PyTorch weights) | `best.pt` | 18,759 |
| Quantized | static INT8 (ONNX Runtime) | `best_int8.onnx` | 9,783 |
| Pruned | 15% structured pruning + fine-tuning | `pruned15_finetuned.pt` | 15,619 |
| **Pruned + quantized** | pruning, then static INT8 | `pruned15_finetuned_int8.onnx` | **8,232** |

All model files are in `models.zip`. The `.pt` and `.onnx` formats store weights differently, so sizes across formats are not a like-for-like comparison.

The scripts in `compression/verification/` check the ONNX models, inspect the quantization operators, compare FP32 and INT8 outputs and detections, and test the INT8 model with the PPE check.

**The deployed model is the pruned + quantized one**, running at 416 × 416.

---

## 6. Deployment on the Raspberry Pi

Code is in `deployment/`. See [deployment/README.md](deployment/README.md) for wiring, setup, configuration and the run command. In short:

```
# first extract models.zip and copy pruned15_finetuned_int8.onnx into deployment/
cd deployment
python main_led.py
```

---

## 7. Limitations

- **Small dataset** (325 images). Results may not carry over to other labs, lighting, or clothing.
- **No separate test set.** The validation set was also used to select the best checkpoint, so the reported metrics are likely optimistic.
- **Compressed models were not separately evaluated** on the validation set. The metrics above are for the baseline model only. The compressed models were exercised end-to-end on the Raspberry Pi.
- **Simple person association.** Items are assigned to people by box containment, which may fail when people overlap.
- **Door is simulated.** Only the LEDs are physical outputs.
- **Gate thresholds are permissive** (`ACCEPT_RATIO = 0.1` in `gate.py`) and were chosen for demonstration. They should be tightened for real use.

---

## 8. Reproducing the work

1. Install dependencies: `pip install -r requirements.txt`
2. Place the dataset as described in section 3 and set its path at the top of the training notebook.
3. Train the YOLO model (`training/`), then follow the steps in [compression/README.md](compression/README.md).
4. Copy the pruned + quantized model and the files in `deployment/` onto the Pi.

## 9. Future directions

1. Connect a real lock through a relay on a GPIO pin, replacing the print-only `unlock_door()`.
2. Collect more, and more varied, data across people, lighting and clothing, and tune the gate thresholds on real footage.
3. Log violations to a central dashboard for history and statistics.