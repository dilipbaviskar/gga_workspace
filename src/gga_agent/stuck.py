"""Cheap stuck-screen detector: mean abs difference of 64x36 grayscale thumbnails."""
from __future__ import annotations
import io
import numpy as np
from PIL import Image


def thumb(jpeg: bytes) -> np.ndarray:
    # draft() lets libjpeg decode at 1/2-1/8 scale before the resize - ~2x faster for a
    # 64x36 thumbnail and the mean-abs-diff signal is unaffected (error is correlated
    # between consecutive frames, so it cancels in the difference).
    im = Image.open(io.BytesIO(jpeg))
    im.draft('L', (64, 36))
    return np.asarray(im.convert('L').resize((64, 36)), dtype=np.float32)


class StuckDetector:
    def __init__(self, threshold: float = 1.0, turns: int = 6):
        self.threshold, self.turns = threshold, turns
        self.reset()

    def reset(self):
        self.prev, self.still = None, 0

    def update(self, jpeg: bytes, count: bool = True) -> bool:
        """True when the screen has barely changed for `turns` observations in a row.
        count=False still refreshes `prev` (so the next delta stays per-step) but does
        not feed the still-counter — used for frames a recovery script produced."""
        cur = thumb(jpeg)
        small = self.prev is not None and np.abs(cur - self.prev).mean() < self.threshold
        if count:
            self.still = self.still + 1 if small else 0
        self.prev = cur
        return self.still >= self.turns


# Recovery order. Centre click and keys only: edge clicks can hit links (page reload = game restarts,
# >= 5 s lost) and, in some games, a pointer at the window edge scrolls the camera.
RECOVERY = [('key', 'Space'), ('key', 'Enter'), ('click', (0.5, 0.5)), ('key', 'Escape'), ('click', (0.5, 0.62)),
            ('key', 'ArrowRight'), ('key', 'ArrowLeft')]
