from collections import deque
import cv2
from functions import FONT

WINDOW = 10               # inference results considered per decision
ACCEPT_RATIO = 0.1        # fraction of the window that must be fully compliant; tune on real footage
# MIN_PERSON_AREA = 0.15    # person box must cover >= 15% of the frame to count as "at the door"
UNLOCK_SECONDS = 5
EDGE_MARGIN = 0.01   # fraction of the frame the box must stay away from every edge
MIN_ASPECT = 1.3     # min box height/width; tune on real footage
MIN_IOU = 0.3 

MODE_COLORS = {"IDLE": (120, 120, 120), "CHECKING": (0, 165, 255), "GRANTED": (0, 200, 0)}

state = {"mode": "IDLE", "history": deque(maxlen=WINDOW), "until": 0.0, "last_box": None}

def iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(ix2 - ix1, 0) * max(iy2 - iy1, 0)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / max(union, 1)

def unlock_door():
    print("DOOR UNLOCKED")    # replace with the GPIO / relay call on the device


def lock_door():
    print("DOOR LOCKED")


def people_near_door(people, frame_w, frame_h):
    """
    near = []
    for p in people:
        x1, y1, x2, y2 = p["box"]
        if (x2 - x1) * (y2 - y1) / (frame_w * frame_h) >= MIN_PERSON_AREA:
            near.append(p)
    """
    return list(people)

def is_full_body(box, frame_w, frame_h):
    x1, y1, x2, y2 = box
    mx, my = frame_w * EDGE_MARGIN, frame_h * EDGE_MARGIN
    inside = x1 >= mx and y1 >= my and x2 <= frame_w - mx and y2 <= frame_h - my
    return inside and (y2 - y1) / max(x2 - x1, 1) >= MIN_ASPECT

def update(people, frame_w, frame_h, now):
    """Call once per inference with the output of check_people.
    Returns (mode, missing, n_near)."""
    s = state

    if s["mode"] == "GRANTED":
        if now >= s["until"]:
            lock_door()
            s["mode"] = "IDLE"
            s["history"].clear()
            s["last_box"] = None
        return s["mode"], [], 0

    near = people_near_door(people, frame_w, frame_h)
    if not near:
        s["mode"] = "IDLE"
        s["history"].clear()
        s["last_box"] = None
        return "IDLE", [], 0

    s["mode"] = "CHECKING"
    if len(near) > 1:
        s["history"].clear()
        s["last_box"] = None
        return "CHECKING", ["one person at a time"], len(near)

    box = near[0]["box"]
    if not is_full_body(box, frame_w, frame_h):
        s["history"].clear()
        s["last_box"] = None
        return "CHECKING", ["full body not visible"], 1

    # a different person has stepped in: don't inherit the previous person's results
    if s["last_box"] is not None and iou(box, s["last_box"]) < MIN_IOU:
        s["history"].clear()
    s["last_box"] = box

    s["history"].append(near[0]["ok"])
    if len(s["history"]) == WINDOW and sum(s["history"]) / WINDOW >= ACCEPT_RATIO:
        unlock_door()
        s["mode"] = "GRANTED"
        s["until"] = now + UNLOCK_SECONDS
    return s["mode"], near[0]["missing"], 1


def draw_gate(img, mode, people):
    if mode == "GRANTED":
        text, color = "ACCESS GRANTED", (0, 200, 0)
    elif not people:
        text, color = "NO PERSON", (120, 120, 120)
    elif all(p["ok"] for p in people):
        text, color = "ALL COMPLIANT", (0, 200, 0)
    else:
        text = "MISSING: " + ", ".join(m for p in people for m in p["missing"])
        color = (0, 0, 230)

    (tw, th), _ = cv2.getTextSize(text, FONT, 0.8, 2)
    h, w = img.shape[:2]
    x, y = (w - tw) // 2, h - 20
    cv2.rectangle(img, (x - 12, y - th - 10), (x + tw + 12, y + 10), color, -1)
    cv2.putText(img, text, (x, y), FONT, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
