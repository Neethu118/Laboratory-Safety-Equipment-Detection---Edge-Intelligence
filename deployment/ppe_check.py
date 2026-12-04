from collections import Counter
import cv2
from functions import FONT

REQUIRED = {"pants": 1, "goggles": 1, "lab coat": 1, "gloves": 2, "shoes": 2}
OK_COLOR = (0, 200, 0)
BAD_COLOR = (0, 0, 230)
GRAY = (120, 120, 120)


def check_people(dets,required=None):
    """dets: list of (cls_id, name, conf, (x1, y1, x2, y2)).
    Assigns each non-person box to the smallest person box containing its center,
    then compares the counts against REQUIRED."""
    required=REQUIRED if required is None else required
    people = [{"box": d[3], "counts": Counter()} for d in dets if d[1] == "person"]

    for _, name, _, (x1, y1, x2, y2) in dets:
        if name == "person":
            continue
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        best = None
        for p in people:
            px1, py1, px2, py2 = p["box"]
            if px1 <= cx <= px2 and py1 <= cy <= py2:
                area = (px2 - px1) * (py2 - py1)
                if best is None or area < best[0]:
                    best = (area, p)
        if best:
            best[1]["counts"][name] += 1

    for p in people:
        p["missing"] = [f"{n} {p['counts'][n]}/{need}"
                        for n, need in required.items() if p["counts"][n] < need]
        p["ok"] = not p["missing"]
    return people


def draw_people(img, people):
    """Green box + 'OK' for compliant people, red box + missing items otherwise."""
    for i, p in enumerate(people):
        x1, y1, x2, y2 = p["box"]
        color = OK_COLOR if p["ok"] else BAD_COLOR
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3)

        label = f"P{i + 1} OK" if p["ok"] else f"P{i + 1} MISSING: " + ", ".join(p["missing"])
        (tw, th), base = cv2.getTextSize(label, FONT, 0.5, 1)
        top = max(y1 - th - base - 6, 0)
        cv2.rectangle(img, (x1, top), (x1 + tw + 8, top + th + base + 6), color, -1)
        cv2.putText(img, label, (x1 + 4, top + th + 2), FONT, 0.5, (255, 255, 255), 1, cv2.LINE_AA)


def draw_banner(img, people):
    """Scene-level status in the top-right corner."""
    n_bad = sum(not p["ok"] for p in people)
    if not people:
        text, color = "NO PERSON", GRAY
    elif n_bad:
        text, color = f"VIOLATION  {n_bad}/{len(people)} non-compliant", BAD_COLOR
    else:
        text, color = f"ALL COMPLIANT  ({len(people)})", OK_COLOR

    (tw, th), _ = cv2.getTextSize(text, FONT, 0.6, 2)
    x = img.shape[1] - tw - 20
    cv2.rectangle(img, (x, 0), (img.shape[1], th + 18), color, -1)
    cv2.putText(img, text, (x + 10, th + 8), FONT, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
