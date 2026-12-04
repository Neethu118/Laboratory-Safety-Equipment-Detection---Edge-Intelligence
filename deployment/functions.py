import cv2

WINDOW = "PPE detection (q to quit)"
FONT = cv2.FONT_HERSHEY_SIMPLEX
HUD_SCALE = 0.45
LABEL_SCALE = 0.5
LINE_H = 18
HUD_WIDTH = 240
HUD_ALPHA = 0.6

# BGR colors per class name; unknown classes fall back to the palette
CLASS_COLORS = {
    "person": (255, 144, 30),
    "goggles": (0, 215, 255),
    "lab coat": (80, 200, 80),
    "pants": (200, 120, 200),
    "gloves": (0, 140, 255),
    "shoes": (60, 60, 230),
}
PALETTE = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255)]


def color_for(cls_id, name):
    return CLASS_COLORS.get(name, PALETTE[cls_id % len(PALETTE)])


def count_classes(dets):
    counts = {}
    for _, name, _, _ in dets:
        counts[name] = counts.get(name, 0) + 1
    return counts


def draw_detections(img, dets):
    """Draw boxes with 'name conf' labels on a filled background. Modifies img."""
    for cls_id, name, conf, (x1, y1, x2, y2) in dets:
        color = color_for(cls_id, name)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)

        label = f"{name} {conf:.2f}"
        (tw, th), base = cv2.getTextSize(label, FONT, LABEL_SCALE, 1)
        top = max(y1 - th - base - 4, 0)
        cv2.rectangle(img, (x1, top), (x1 + tw + 6, top + th + base + 4), color, -1)
        cv2.putText(img, label, (x1 + 3, top + th + 1), FONT, LABEL_SCALE,
                    (0, 0, 0), 1, cv2.LINE_AA)


def draw_hud(img, frame_idx, total_frames, fps_src, proc_fps, latency, every_n,
             inferred, threshold, counts):
    """Semi-transparent info panel (top-left) plus a progress bar (bottom)."""
    h, w = img.shape[:2]
    n_rows = 5 + max(len(counts), 1)
    panel_h = LINE_H * n_rows + 12

    overlay = img.copy()
    cv2.rectangle(overlay, (0, 0), (HUD_WIDTH, panel_h), (0, 0, 0), -1)
    cv2.addWeighted(overlay, HUD_ALPHA, img, 1 - HUD_ALPHA, 0, img)

    def text(s, row, color=(255, 255, 255), x=8):
        cv2.putText(img, s, (x, 6 + LINE_H * (row + 1) - 4), FONT, HUD_SCALE,
                    color, 1, cv2.LINE_AA)

    total = f"/{total_frames}" if total_frames > 0 else ""
    text(f"frame {frame_idx}{total}   t={frame_idx / fps_src:.1f}s", 0)
    text(f"fps {proc_fps:.1f}  |  every {every_n}th", 1)

    inf_fps = 1000 / latency if latency > 0 else 0.0
    text(f"latency {latency:.1f} ms  |  {inf_fps:.1f} inf/s", 2)

    status_color = (0, 255, 0) if inferred else (150, 150, 150)
    cv2.circle(img, (14, 6 + LINE_H * 4 - 8), 5, status_color, -1)
    text("INFERENCE" if inferred else "held boxes", 3, status_color, x=26)

    text("detections:", 4, (200, 200, 200))
    if not counts:
        text("none", 5, (150, 150, 150), x=26)
    for i, (name, n) in enumerate(counts.items()):
        row = 5 + i
        cls_color = CLASS_COLORS.get(name, (255, 255, 255))
        cv2.rectangle(img, (10, 6 + LINE_H * row + 3), (18, 6 + LINE_H * row + 11), cls_color, -1)
        text(f"{name}: {n}", row, x=26)

    if total_frames > 0:
        bar_w = int(w * frame_idx / total_frames)
        cv2.rectangle(img, (0, h - 4), (w, h), (50, 50, 50), -1)
        cv2.rectangle(img, (0, h - 4), (bar_w, h), (0, 255, 0), -1)


def show(img):
    """Display the frame. Returns False if the user pressed q."""
    cv2.imshow(WINDOW, img)
    return (cv2.waitKey(1) & 0xFF) != ord("q")

DISPLAY_WIDTH = 1280    # window width in pixels; height follows the video's aspect ratio
FULLSCREEN = False      # True = open fullscreen (the frame is scaled to fit)


def init_window(frame_w, frame_h):
    """Create a resizable window that keeps the video's aspect ratio."""
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    if FULLSCREEN:
        cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    else:
        cv2.resizeWindow(WINDOW, DISPLAY_WIDTH, int(DISPLAY_WIDTH * frame_h / frame_w))