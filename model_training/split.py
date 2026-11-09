import random
import shutil
from pathlib import Path

SRC = Path("dataset")
DST = Path("dataset_split")
VAL_FRACTION = 0.2
SEED = 42
IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}

images = sorted(p for p in (SRC / "images").iterdir() if p.suffix.lower() in IMG_EXTS)
random.seed(SEED)
random.shuffle(images)

n_val = max(1, round(len(images) * VAL_FRACTION))
splits = {"val": images[:n_val], "train": images[n_val:]}

for split, files in splits.items():
    (DST / "images" / split).mkdir(parents=True, exist_ok=True)
    (DST / "labels" / split).mkdir(parents=True, exist_ok=True)
    for img in files:
        shutil.copy(img, DST / "images" / split / img.name)
        label = SRC / "labels" / f"{img.stem}.txt"
        if label.exists():
            shutil.copy(label, DST / "labels" / split / label.name)
        else:
            print(f"no label for {img.name} (treated as background)")

print({k: len(v) for k, v in splits.items()})