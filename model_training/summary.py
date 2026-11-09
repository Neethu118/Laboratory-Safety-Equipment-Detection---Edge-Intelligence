import csv
import os
from collections import Counter, defaultdict
from statistics import median

import matplotlib
matplotlib.use("Agg")                  # no display needed (works on Kaggle)
import matplotlib.pyplot as plt
import numpy as np
import yaml
from PIL import Image

DATASET_DIR = "dataset_split"          # folder with images/, labels/, data.yaml
YAML_PATH = os.path.join(DATASET_DIR, "data.yaml")
OUTPUT_DIR = "dataset_summary"         # charts and text summary are saved here
SPLITS = ["train", "val"]
IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SMALL_AREA = 0.01                      # box covering < 1% of the image counts as small
MIN_INSTANCES = 30                     # warn if a class has fewer instances than this
PERSON_ID = 0                          # class ID of "person" in data.yaml
TOP_COMBOS = 15                        # how many combinations to print and plot
DPI = 150
SPLIT_COLORS = {"train": "#4C78A8", "val": "#F58518"}

report = []


def out(line=""):
    print(line)
    report.append(line)


def load_names(path):
    with open(path) as f:
        names = yaml.safe_load(f)["names"]
    return dict(enumerate(names)) if isinstance(names, list) else {int(k): v for k, v in names.items()}


def analyze_split(split, names):
    img_dir = os.path.join(DATASET_DIR, "images", split)
    lbl_dir = os.path.join(DATASET_DIR, "labels", split)
    images = sorted(f for f in os.listdir(img_dir) if os.path.splitext(f)[1].lower() in IMG_EXTS)
    label_files = {f for f in os.listdir(lbl_dir) if f.endswith(".txt")}

    s = {
        "n_images": len(images),
        "missing_labels": [],
        "empty_labels": [],
        "bad_lines": [],
        "orphan_labels": sorted(label_files - {os.path.splitext(f)[0] + ".txt" for f in images}),
        "instances": Counter(),
        "images_with": Counter(),
        "areas": defaultdict(list),
        "small": Counter(),
        "boxes_per_image": [],
        "sizes": Counter(),
        "combos": Counter(),           # classes present per image
        "person_combos": Counter(),    # PPE items inside each person box
    }

    for img in images:
        with Image.open(os.path.join(img_dir, img)) as im:
            s["sizes"][im.size] += 1

        lbl = os.path.splitext(img)[0] + ".txt"
        if lbl not in label_files:
            s["missing_labels"].append(img)
            s["boxes_per_image"].append(0)
            s["combos"][frozenset()] += 1
            continue

        with open(os.path.join(lbl_dir, lbl)) as f:
            lines = [ln.split() for ln in f.read().strip().splitlines() if ln.strip()]
        if not lines:
            s["empty_labels"].append(img)

        seen, n_boxes, boxes = set(), 0, []
        for parts in lines:
            try:
                cls = int(parts[0])
                x, y, w, h = map(float, parts[1:5])
                assert len(parts) == 5 and cls in names
                assert all(0 <= v <= 1 for v in (x, y, w, h)) and w > 0 and h > 0
            except (ValueError, AssertionError):
                s["bad_lines"].append(f"{lbl}: {' '.join(parts)}")
                continue
            n_boxes += 1
            s["instances"][cls] += 1
            seen.add(cls)
            s["areas"][cls].append(w * h)
            boxes.append((cls, x, y, w, h))
            if w * h < SMALL_AREA:
                s["small"][cls] += 1

        for cls in seen:
            s["images_with"][cls] += 1
        s["boxes_per_image"].append(n_boxes)
        s["combos"][frozenset(seen)] += 1

        # PPE per person: a class counts as "inside" if its box center lies in the person box
        for pc, px, py, pw, ph in boxes:
            if pc != PERSON_ID:
                continue
            inside = {
                c for c, x, y, _, _ in boxes
                if c != PERSON_ID and abs(x - px) <= pw / 2 and abs(y - py) <= ph / 2
            }
            s["person_combos"][frozenset(inside)] += 1
    return s


def combo_label(fs):
    return " + ".join(names[c] for c in sorted(fs)) or "(nothing)"


def merged(key):
    total = Counter()
    for sp in SPLITS:
        total.update(stats[sp][key])
    return total


def save_fig(fig, name):
    path = os.path.join(OUTPUT_DIR, name)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    print("saved", path)


# ---------------------------------------------------------------- plots
def plot_class_counts():
    ids = list(names)
    x = np.arange(len(ids))
    width = 0.8 / len(SPLITS)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, key, title in [(axes[0], "instances", "Instances per class"),
                           (axes[1], "images_with", "Images containing each class")]:
        for i, sp in enumerate(SPLITS):
            vals = [stats[sp][key][c] for c in ids]
            bars = ax.bar(x + i * width - 0.4 + width / 2, vals, width, label=sp, color=SPLIT_COLORS.get(sp))
            ax.bar_label(bars, fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels([names[c] for c in ids], rotation=20)
        ax.set_title(title)
        ax.legend()
    if key == "images_with":
        axes[0].axhline(MIN_INSTANCES, color="red", ls="--", lw=1)
        axes[0].text(len(ids) - 0.5, MIN_INSTANCES, f" min {MIN_INSTANCES}", color="red", va="bottom", ha="right", fontsize=8)
    save_fig(fig, "1_class_counts.png")


def plot_areas():
    data, labels = [], []
    for c, n in names.items():
        areas = [a * 100 for sp in SPLITS for a in stats[sp]["areas"][c]]
        if areas:
            data.append(areas)
            labels.append(f"{n}\n(n={len(areas)})")
    if not data:
        return
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.boxplot(data, labels=labels, showfliers=True)
    ax.set_yscale("log")
    ax.axhline(SMALL_AREA * 100, color="red", ls="--", lw=1)
    ax.text(0.55, SMALL_AREA * 100, " small-object threshold", color="red", va="bottom", fontsize=8)
    ax.set_ylabel("box area (% of image, log scale)")
    ax.set_title("Box size per class")
    save_fig(fig, "2_box_sizes.png")


def plot_boxes_per_image():
    fig, ax = plt.subplots(figsize=(8, 4.5))
    top = max((max(stats[sp]["boxes_per_image"], default=0) for sp in SPLITS), default=0)
    bins = np.arange(0, top + 2) - 0.5
    ax.hist([stats[sp]["boxes_per_image"] for sp in SPLITS], bins=bins, stacked=True,
            label=SPLITS, color=[SPLIT_COLORS.get(sp) for sp in SPLITS])
    ax.set_xlabel("boxes in image")
    ax.set_ylabel("images")
    ax.set_title("Boxes per image")
    ax.legend()
    save_fig(fig, "3_boxes_per_image.png")


def plot_combo_bars(counter, title, unit, filename):
    items = counter.most_common(TOP_COMBOS)
    if not items:
        return
    n = sum(counter.values())
    labels = [combo_label(fs) for fs, _ in items][::-1]
    counts = [c for _, c in items][::-1]
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(items) + 1.5))
    bars = ax.barh(labels, counts, color="#54A24B")
    ax.bar_label(bars, labels=[f"{c} ({c / n * 100:.0f}%)" for c in counts], fontsize=8, padding=3)
    ax.set_xlabel(unit)
    ax.set_title(title)
    ax.margins(x=0.15)
    save_fig(fig, filename)


def plot_cooccurrence():
    ids = list(names)
    mat = np.zeros((len(ids), len(ids)), dtype=int)
    for fs, cnt in merged("combos").items():
        for i, a in enumerate(ids):
            for j, b in enumerate(ids):
                if a in fs and b in fs:
                    mat[i, j] += cnt
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(mat, cmap="Blues")
    ax.set_xticks(range(len(ids)))
    ax.set_yticks(range(len(ids)))
    ax.set_xticklabels([names[c] for c in ids], rotation=30, ha="right")
    ax.set_yticklabels([names[c] for c in ids])
    for i in range(len(ids)):
        for j in range(len(ids)):
            ax.text(j, i, mat[i, j], ha="center", va="center",
                    color="white" if mat[i, j] > mat.max() / 2 else "black")
    ax.set_title("Co-occurrence (images containing both classes)")
    fig.colorbar(im, ax=ax, fraction=0.046)
    save_fig(fig, "6_cooccurrence.png")


# ---------------------------------------------------------------- run
os.makedirs(OUTPUT_DIR, exist_ok=True)
names = load_names(YAML_PATH)
stats = {sp: analyze_split(sp, names) for sp in SPLITS}

out("=" * 70)
out(f"Dataset: {os.path.abspath(DATASET_DIR)}")
out(f"Classes ({len(names)}): " + ", ".join(f"{i}={n}" for i, n in names.items()))
out("=" * 70)

for sp, s in stats.items():
    bpi = s["boxes_per_image"]
    out(f"\n[{sp}] {s['n_images']} images, {sum(s['instances'].values())} boxes")
    if bpi:
        out(f"  boxes/image: min {min(bpi)}, median {median(bpi)}, max {max(bpi)}")
    out("  image sizes: " + ", ".join(f"{w}x{h} ({n})" for (w, h), n in s["sizes"].most_common(5)))
    out(f"  missing label files: {len(s['missing_labels'])}")
    out(f"  empty label files:   {len(s['empty_labels'])}")
    out(f"  invalid lines:       {len(s['bad_lines'])}")
    out(f"  orphan labels:       {len(s['orphan_labels'])}")
    for item in s["missing_labels"][:5]:
        out(f"    no label: {item}")
    for item in s["bad_lines"][:5]:
        out(f"    bad line: {item}")

out("\nPer-class summary")
header = f"{'class':<10}" + "".join(f"{sp + ' inst':>11}{sp + ' imgs':>11}" for sp in SPLITS) + f"{'med area%':>11}{'small%':>9}"
out(header)
out("-" * len(header))
csv_rows = []
for cid, name in names.items():
    row = f"{name:<10}"
    csv_row = {"class": name}
    for sp in SPLITS:
        row += f"{stats[sp]['instances'][cid]:>11}{stats[sp]['images_with'][cid]:>11}"
        csv_row[f"{sp}_instances"] = stats[sp]["instances"][cid]
        csv_row[f"{sp}_images"] = stats[sp]["images_with"][cid]
    areas = [a for sp in SPLITS for a in stats[sp]["areas"][cid]]
    small = sum(stats[sp]["small"][cid] for sp in SPLITS)
    row += f"{median(areas) * 100:>11.2f}" if areas else f"{'-':>11}"
    row += f"{small / len(areas) * 100:>9.0f}" if areas else f"{'-':>9}"
    csv_row["median_area_pct"] = round(median(areas) * 100, 3) if areas else ""
    csv_row["small_pct"] = round(small / len(areas) * 100, 1) if areas else ""
    csv_rows.append(csv_row)
    out(row)

with open(os.path.join(OUTPUT_DIR, "class_summary.csv"), "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(csv_rows[0]))
    writer.writeheader()
    writer.writerows(csv_rows)

for title, key, unit in [("Class combinations per image", "combos", "imgs"),
                         ("PPE worn per person (items inside each person box)", "person_combos", "persons")]:
    total = merged(key)
    n = sum(total.values())
    out(f"\n{title}")
    for fs, count in total.most_common(TOP_COMBOS):
        out(f"  {count:>5} {unit} ({count / n * 100:>4.0f}%)  {combo_label(fs)}")
    if len(total) > TOP_COMBOS:
        out(f"  ... {len(total) - TOP_COMBOS} more combinations")

out("\nWarnings")
warned = False
for cid, name in names.items():
    total = sum(stats[sp]["instances"][cid] for sp in SPLITS)
    if total < MIN_INSTANCES:
        out(f"  '{name}' has only {total} instances (< {MIN_INSTANCES})")
        warned = True
    for sp in SPLITS:
        if stats[sp]["instances"][cid] == 0:
            out(f"  '{name}' has no instances in {sp}")
            warned = True
if not warned:
    out("  none")

with open(os.path.join(OUTPUT_DIR, "summary.txt"), "w") as f:
    f.write("\n".join(report))

print()
plot_class_counts()
plot_areas()
plot_boxes_per_image()
plot_combo_bars(merged("combos"), "Class combinations per image", "images", "4_combos_per_image.png")
plot_combo_bars(merged("person_combos"), "PPE worn per person", "persons", "5_ppe_per_person.png")
plot_cooccurrence()
print("\nAll outputs in:", os.path.abspath(OUTPUT_DIR))