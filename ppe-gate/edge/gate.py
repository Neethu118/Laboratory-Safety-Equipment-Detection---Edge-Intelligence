import logging
from collections import deque
import cv2
from functions import FONT

log = logging.getLogger("gate")

WINDOW = 10               # inference results considered per decision
ACCEPT_RATIO = 0.6        # fraction of the window that must be fully compliant; tune on real footage
MIN_PERSON_AREA = 0.15    # person box must cover >= 15% of the frame to count as "in front of the camera"
PASS_HOLD_SECONDS = 5     # after a pass, the result is held this long before the next person is checked
EDGE_MARGIN = 0.01        # fraction of the frame a person box must stay away from every edge
MIN_ASPECT = 1.3          # min box height/width; below this the person is probably cropped or crouching
MIN_IOU = 0.3             # below this overlap between consecutive checks, treat it as a different person
CLEAR_RETRY_SECONDS = 1   # if clear_pass() fails, try again after this long

REASON_MULTIPLE = "one person at a time"
REASON_PARTIAL = "full body not visible"
GATE_REASONS = (REASON_MULTIPLE, REASON_PARTIAL)

MODE_COLORS = {"IDLE": (120, 120, 120), "CHECKING": (0, 165, 255), "GRANTED": (0, 200, 0)}

state = {"mode": "IDLE", "history": deque(maxlen=WINDOW), "until": 0.0, "last_box": None,
         "started": 0.0, "reason": "", "last_missing": None, "last_issue": ""}


def signal_pass():
    """Called when a person passes the check. Returns True on success.
    No hardware is connected, so this does nothing; it is the place to switch a light or relay if one is added."""
    return True


def clear_pass():
    """Called when the pass result ends. Returns True on success (see signal_pass)."""
    return True


def people_in_range(people, frame_w, frame_h):
    near = []
    for p in people:
        x1, y1, x2, y2 = p["box"]
        if (x2 - x1) * (y2 - y1) / (frame_w * frame_h) >= MIN_PERSON_AREA:
            near.append(p)
    return near


def is_full_body(box, frame_w, frame_h):
    x1, y1, x2, y2 = box
    mx, my = frame_w * EDGE_MARGIN, frame_h * EDGE_MARGIN
    inside = x1 >= mx and y1 >= my and x2 <= frame_w - mx and y2 <= frame_h - my
    return inside and (y2 - y1) / max(x2 - x1, 1) >= MIN_ASPECT


def iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(ix2 - ix1, 0) * max(iy2 - iy1, 0)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / max(union, 1)


def _clear():
    state["history"].clear()
    state["last_box"] = None
    state["reason"] = ""
    state["last_missing"] = None


def _set_reason(reason):
    """Log only when the blocking reason changes, not on every frame."""
    if reason != state["reason"]:
        if reason:
            log.info("check blocked: %s", reason)
        elif state["reason"]:
            log.info("check can continue (was: %s)", state["reason"])
        state["reason"] = reason


def update(people, frame_w, frame_h, now):
    """Call once per inference with the output of check_people.
    Returns (mode, reason, missing, n_near): reason is "" or one of GATE_REASONS, missing lists PPE items."""
    s = state

    if s["mode"] == "GRANTED":
        if now >= s["until"]:
            if clear_pass():
                s["mode"] = "IDLE"
                _clear()
                log.info("pass result cleared after %s s; ready for the next person", PASS_HOLD_SECONDS)
            else:
                s["until"] = now + CLEAR_RETRY_SECONDS      # keep trying
        return s["mode"], "", [], 0

    near = people_in_range(people, frame_w, frame_h)
    if not near:
        if s["mode"] == "CHECKING":
            log.info("check abandoned after %.1f s, nobody in front of the camera (last issue: %s)",
                     now - s["started"], s["last_issue"] or "none")
        s["mode"] = "IDLE"
        _clear()
        return "IDLE", "", [], 0

    if s["mode"] != "CHECKING":
        s["mode"] = "CHECKING"
        s["started"] = now
        s["last_issue"] = ""
        log.info("check started: %d person(s) in front of the camera", len(near))

    if len(near) > 1:
        s["history"].clear()
        s["last_box"] = None
        _set_reason(REASON_MULTIPLE)
        s["last_issue"] = REASON_MULTIPLE
        return "CHECKING", REASON_MULTIPLE, [], len(near)

    person = near[0]
    box = person["box"]
    if not is_full_body(box, frame_w, frame_h):
        s["history"].clear()
        s["last_box"] = None
        _set_reason(REASON_PARTIAL)
        s["last_issue"] = REASON_PARTIAL
        return "CHECKING", REASON_PARTIAL, person["missing"], 1
    _set_reason("")

    # a different person has stepped in: do not inherit the previous person's results
    if s["last_box"] is not None and iou(box, s["last_box"]) < MIN_IOU:
        log.info("a different person is now being checked; results so far discarded")
        s["history"].clear()
    s["last_box"] = box

    s["history"].append(person["ok"])
    s["last_issue"] = ", ".join(person["missing"])
    if person["missing"] != s["last_missing"]:
        log.debug("ppe: %s", "all items present" if person["ok"] else "missing " + ", ".join(person["missing"]))
        s["last_missing"] = person["missing"]

    if len(s["history"]) == WINDOW and sum(s["history"]) / WINDOW >= ACCEPT_RATIO:
        if signal_pass():
            log.info("CHECK PASSED after %.1f s (%d of %d recent checks compliant, missing on last check: %s)",
                     now - s["started"], sum(s["history"]), WINDOW, s["last_issue"] or "nothing")
            s["mode"] = "GRANTED"
            s["until"] = now + PASS_HOLD_SECONDS
        else:
            log.error("the check passed but signal_pass() failed")
    return s["mode"], "", person["missing"], 1


def draw_gate(img, mode, reason, missing):
    """Status bar at the bottom center: mode, plus the blocking reason or what is missing while checking."""
    text = {"IDLE": "WAITING FOR A PERSON",
            "CHECKING": "CHECKING: " + (reason or ", ".join(missing) or "all items present"),
            "GRANTED": "PPE CHECK PASSED"}[mode]
    (tw, th), _ = cv2.getTextSize(text, FONT, 0.8, 2)
    h, w = img.shape[:2]
    x, y = (w - tw) // 2, h - 20
    cv2.rectangle(img, (x - 12, y - th - 10), (x + tw + 12, y + 10), MODE_COLORS[mode], -1)
    cv2.putText(img, text, (x, y), FONT, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
