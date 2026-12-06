# Action Space & Stuck Detector Guide

These two files are helper modules for a game-playing AI agent (built for the **Drex Max starter** using the `gga.protocol` framework). Together, they dynamically build the agent's available controls for any new game and detect when the game screen freezes so the agent can recover.

---

## 1. `action_space.py` — Dynamic Action Builder

Instead of using a fixed keyboard layout and a static 15×13 click grid for every game, this module reads a game's text instructions and builds a tailored dictionary of up to **255 actions** (`MAX_SLOTS = 255`).

* **`parse_controls(text)`:** Scans the game's controls and description text using keyword checks and regex to detect required inputs. It looks for `wasd`, arrow keys, named keys (`Space`, `Enter`, `Shift`, etc.), quoted keys (e.g., `'R'`), key lists (e.g., `Q, W, E or R`), and mouse actions (click, right-click, hold mouse, hover + key, drag, scroll).
* **`best_grid(n, aspect)`:** Calculates the `(cols, rows)` click grid that fits within `n` slots while staying as close as possible to the screen's aspect ratio (default `16:10`).
* **`build_options(text, width, height, max_slots)`:** Assembles a `name -> spec` dictionary in priority order:
  1. A `wait` action.
  2. Single key holds (detected keys first, followed by `BASE_KEYS`).
  3. Movement combos (diagonals and left/right + `Space`) when arrow keys or WASD are present, plus fallback keys (`zxcqerf`) if no keys were mentioned.
  4. Coarse mouse macro grids when mentioned: right-click (30 cells), aim + hold left button (48 cells), and hover + key press (12 cells per letter, up to 4 letters).
  5. A standard left-click grid filling the remaining slots (at least 24 cells for menus; capped at 40 for keyboard-only games).
* **`to_action(spec, width, height)`:** Converts a chosen option's `spec` dictionary into a `gga.protocol.Action`. It maps normalized `(fx, fy)` coordinates to pixel `(x, y)` coordinates and wraps key holds or mouse macros into timed `sequence` steps (for example, releasing keys for 50 ms before holding them again so repeated choices register as fresh presses).

---

## 2. `stuck.py` — Stuck-Screen Detector & Recovery

This module detects when the game is frozen on a title screen, pause menu, or dead state, and provides safe inputs to unstick it.

* **`thumb(jpeg)`:** Downscales raw JPEG screenshot bytes into a 64×36 grayscale NumPy array (`float32`) for fast comparison.
* **`StuckDetector(threshold=1.0, turns=6)`:** Tracks consecutive frames with minimal visual change. Calling `update(jpeg)` computes the mean absolute pixel difference between the current and previous thumbnail; if it stays below `threshold` for `turns` consecutive observations, it returns `True`. `reset()` clears the counter and previous frame.
* **`RECOVERY`:** A prioritized list of safe fallback inputs (`Space`, `Enter`, centre clicks at `(0.5, 0.5)` and `(0.5, 0.62)`, `Escape`, `ArrowRight`, `ArrowLeft`). It deliberately avoids clicking screen edges so the agent does not accidentally trigger page reloads or edge-scroll the camera.

---

## 3. How to Use Them Together

Call `build_options()` and `detector.reset()` once whenever a new game starts, then use `detector.update()` and `to_action()` inside your agent's main loop:

```python
from action_space import build_options, to_action
from stuck import StuckDetector, RECOVERY

detector = StuckDetector(threshold=1.0, turns=6)
options = {}
recovery_idx = 0

# 1. Run once when a new game is detected
brief = f"{obs.info.get('controls', '')} {obs.info.get('description', '')}"
options = build_options(brief, width=screen_w, height=screen_h)
detector.reset()
recovery_idx = 0

# 2. Run on every step/turn
if detector.update(obs.image_jpeg):
    kind, val = RECOVERY[recovery_idx % len(RECOVERY)]
    recovery_idx += 1
    # Convert (kind, val) into a key press or click at (val[0] * screen_w, val[1] * screen_h)
else:
    recovery_idx = 0
    choice_name = agent.choose(list(options.keys()))
    action = to_action(options[choice_name], width=screen_w, height=screen_h)
```