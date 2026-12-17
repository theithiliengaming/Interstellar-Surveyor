"""Finding the ping's lit pixels in a frame.

The ping's colour on the ground is not known yet; milestone 0 is how it gets measured. A mask is an HSV colour
range plus optional "it just got brighter" test against the frame before the ping, plus rectangles to ignore
(the HUD, the r_DisplayInfo text, Co-Driver's panels). Settings live in a small JSON file so they can be tuned
per clip and kept with it:

    {"hsv_low": [80, 60, 120], "hsv_high": [110, 255, 255], "min_brighter": 25,
     "ignore": [[1700, 0, 860, 260]], "step": 2}

OpenCV HSV: H is 0-179, S and V 0-255. Rectangles are x, y, w, h in full-size game pixels.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np


@dataclass
class MaskSettings:
    hsv_low: tuple[int, int, int] = (80, 60, 120)
    hsv_high: tuple[int, int, int] = (110, 255, 255)
    min_brighter: int = 0           # 0 = off; else V must rise this much over the frame before the ping
    ignore: list[list[int]] = field(default_factory=list)
    step: int = 1                   # keep every Nth pixel in x and y (fewer points, faster)

    @staticmethod
    def load(path) -> "MaskSettings":
        if path is None:
            return MaskSettings()
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return MaskSettings(**{k: (tuple(v) if k.startswith("hsv") else v) for k, v in d.items()})


def mask(frame_bgr: np.ndarray, s: MaskSettings, before_bgr: np.ndarray | None = None, scale: float = 1.0) -> np.ndarray:
    """uint8 mask (255 = pulse) the size of the frame."""
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, np.array(s.hsv_low, np.uint8), np.array(s.hsv_high, np.uint8))
    if s.min_brighter > 0 and before_bgr is not None:
        v_now = hsv[..., 2]
        v_before = cv2.cvtColor(before_bgr, cv2.COLOR_BGR2HSV)[..., 2]
        rise = cv2.subtract(v_now, v_before)
        m = cv2.bitwise_and(m, cv2.threshold(rise, s.min_brighter - 1, 255, cv2.THRESH_BINARY)[1])
    for x, y, w, h in s.ignore:
        x0, y0 = int(x * scale), int(y * scale)
        m[y0:y0 + int(h * scale) + 1, x0:x0 + int(w * scale) + 1] = 0
    return m


def pixels(m: np.ndarray, step: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """(px, py) of lit pixels, keeping every step-th pixel in each direction."""
    if step > 1:
        sub = np.zeros_like(m)
        sub[::step, ::step] = m[::step, ::step]
        m = sub
    ys, xs = np.nonzero(m)
    return xs.astype(float), ys.astype(float)
