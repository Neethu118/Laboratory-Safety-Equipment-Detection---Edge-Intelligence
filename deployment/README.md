# Raspberry Pi Deployment

Runs the PPE compliance check live on a Raspberry Pi with a Pi camera, shows the result on screen, and drives two LEDs.

```
deployment/
├── main_led.py                     entry point
├── config.txt                      settings (model, camera, thresholds, requirements)
├── ppe_check.py                    assigns items to people, checks the requirement
├── gate.py                         one-person / full-body / steady-compliance logic
├── functions.py                    drawing, on-screen display
└── pruned15_finetuned_int8.onnx    deployed model, copied from ../models.zip
```

## Hardware

- Raspberry Pi with a ribbon-cable Pi camera (used through `picamera2`)
- Two LEDs, each with a series resistor

| LED | GPIO (BCM) | Physical pin |
|---|---|---|
| Green (compliant) | 17 | 11 |
| Red (violation) | 22 | 15 |

No door hardware is connected. Unlocking and locking the door only prints `DOOR UNLOCKED` / `DOOR LOCKED`. To drive a real lock, replace the two functions in `gate.py`.

## Setup

```
sudo apt install python3-picamera2
pip install ultralytics onnxruntime opencv-python numpy gpiozero lgpio
```

`picamera2` normally comes from the Pi OS packages rather than pip. If you use a virtual environment, create it with system site packages so that it can see `picamera2`.

## Run

```
python main_led.py
```

Press `q` in the video window, or Ctrl+C in the terminal, to stop. On exit the door is locked, both LEDs are switched off, and a latency summary is printed.

## What you see

- Boxes for detected items, and a coloured box around each person (green = OK, red = missing items listed)
- A banner with the overall status
- A gate banner at the bottom: `NO PERSON`, `MISSING: ...`, `ALL COMPLIANT`, or `ACCESS GRANTED`
- A small panel with FPS, per-inference latency and detection counts

## Behaviour

1. The model runs on every `N`-th frame (default 5); the last result is shown on the frames in between.
2. LEDs: green = all people compliant, red = someone is missing items, both off = nobody in view.
3. Door gate, in order:
    - exactly one person in view (if there are several, the gate waits; this reason is recorded in the log, not shown on screen)
    - full body visible, meaning inside the frame with a small margin and a tall enough box (also recorded in the log only)
   - compliant in enough of the last 10 inferences (`ACCEPT_RATIO` in `gate.py`)
   - then "unlock" for 5 seconds, and the check starts over

## Configuration (`config.txt`)

| Key | Meaning |
|---|---|
| `MODEL` | model file, relative to this folder |
| `SOURCE` | `picamera`, `0` for a USB webcam, or a video path |
| `CAM_SIZE` | camera resolution, e.g. `(1280, 720)` |
| `N` | run inference every N-th frame |
| `SHOW` | show the video window |
| `SAVE_LOG`, `LOG_PATH` | write gate events to a CSV |
| `THRESHOLD` | default confidence threshold (0.5) |
| `CLASS_THRESHOLD` | lower thresholds for small items (0.35 for goggles, gloves, shoes) |
| `REQUIRED` | items needed per person |

The input size is fixed at 416 in `main_led.py` and matches the exported model.

Gate settings are at the top of `gate.py`: `WINDOW`, `ACCEPT_RATIO`, `UNLOCK_SECONDS`, `EDGE_MARGIN`, `MIN_ASPECT`, `MIN_IOU`. `ACCEPT_RATIO` is set low (0.1) for demonstration and should be raised for stricter control.

## Performance

Every 100 inferences the script prints average, minimum, maximum and 95th-percentile latency and the resulting inference FPS in the terminal.