from collections import deque
import cv2
from functions import FONT

WINDOW = 10               # inference results considered per decision
ACCEPT_RATIO = 0.6        # fraction of the window that must be fully compliant; tune on real footage
MIN_PERSON_AREA = 0.15    # person box must cover >= 15% of the frame to count as "at the door"
UNLOCK_SECONDS = 5

MODE_COLORS = {"IDLE": (120, 120, 120), "CHECKING": (0, 165, 255), "GRANTED": (0, 200, 0)}

state = {"mode": "IDLE", "history": deque(maxlen=WINDOW), "until": 0.0}


def unlock_door():
    print("DOOR UNLOCKED")    # replace with the GPIO / relay call on the device


def lock_door():
    print("DOOR LOCKED")


def people_near_door(people, frame_w, frame_h):
    near = []
    for p in people:
        x1, y1, x2, y2 = p["box"]
        if (x2 - x1) * (y2 - y1) / (frame_w * frame_h) >= MIN_PERSON_AREA:
            near.append(p)
    return near


def update(people, frame_w, frame_h, now):
    """Call once per inference with the output of check_people.
    Returns (mode, missing, n_near)."""
    s = state

    if s["mode"] == "GRANTED":
        if now >= s["until"]:
            lock_door()
            s["mode"] = "IDLE"
            s["history"].clear()
        return s["mode"], [], 0

    near = people_near_door(people, frame_w, frame_h)
    if not near:
        s["mode"] = "IDLE"
        s["history"].clear()
        return "IDLE", [], 0

    s["mode"] = "CHECKING"
    if len(near) > 1:
        s["history"].append(False)
        return "CHECKING", ["one person at a time"], len(near)

    s["history"].append(near[0]["ok"])
    if len(s["history"]) == WINDOW and sum(s["history"]) / WINDOW >= ACCEPT_RATIO:
        unlock_door()
        s["mode"] = "GRANTED"
        s["until"] = now + UNLOCK_SECONDS
    return s["mode"], near[0]["missing"], 1


def draw_gate(img, mode, missing):
    """Status bar at the bottom center: mode, plus what's missing while checking."""
    text = {"IDLE": "DOOR LOCKED - waiting",
            "CHECKING": "CHECKING: " + (", ".join(missing) or "all items present"),
            "GRANTED": "ACCESS GRANTED"}[mode]
    (tw, th), _ = cv2.getTextSize(text, FONT, 0.8, 2)
    h, w = img.shape[:2]
    x, y = (w - tw) // 2, h - 20
    cv2.rectangle(img, (x - 12, y - th - 10), (x + tw + 12, y + 10), MODE_COLORS[mode], -1)
    cv2.putText(img, text, (x, y), FONT, 0.8, (255, 255, 255), 2, cv2.LINE_AA)