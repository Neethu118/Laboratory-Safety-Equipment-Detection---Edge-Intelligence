# Model Training

This folder contains the scripts and notebook used for dataset preparation, analysis, and model training.

## Files

- **train_script.ipynb** – The model training notebook uploaded and executed on Kaggle.
- **split.py** – Splits and organizes the dataset into the folder structure expected by the training script.
- **summary.py** – Analyses the complete dataset and generates a summary of its contents.

## Expected Dataset Structure

The training script expects the dataset to follow the standard YOLO object detection directory structure:

```text
dataset/
│
├── images/
│   ├── train/
│   ├── val/
│   └── test/
│
├── labels/
│   ├── train/
│   ├── val/
│   └── test/
│
└── data.yaml
```

### Directory Description

- **images/** – Contains the images divided into training, validation, and testing sets.
- **labels/** – Contains the corresponding YOLO-format annotation files for each image, with matching filenames.
- **data.yaml** – Specifies the dataset paths, number of classes, and class names.

Each annotation file contains the object class ID and normalized bounding-box coordinates in YOLO format:

```text
class_id x_center y_center width height
```

The `images` and `labels` directories must have matching filenames across their respective splits.

