"""Per-pixel arrival time: when did the ping's crest pass each pixel?

While the camera holds still through a ping, every pixel looks at one fixed spot on the ground. Watching that
pixel's brightness over the frames after the key press, the crest passes at the moment it is brightest. With the
growth curve R(t) that moment gives the shell's radius, and the pixel's ray meets the shell at the ground point.

Compared with reading the lit band off single frames, this gives one depth per pixel, uses every frame, and is
not fooled by how thick the glowing band is. The peak is refined between frames with a parabola through it and
its neighbours, so the timing is finer than the frame rate.

Frames are read one at a time (a full-size burst does not fit in memory as a stack).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .clip import Clip
from .pings import PingWindow, read, value
from .pulse import MaskSettings


@dataclass
class ArrivalMap:
    t: np.ndarray            # (H, W) seconds after the key press; NaN where nothing clearly lit
    rise: np.ndarray         # (H, W) brightness rise at the peak
    width: int
    height: int


def arrival_map(clip: Clip, win: PingWindow, min_rise: float = 30.0, settings: MaskSettings | None = None,
                static: np.ndarray | None = None) -> ArrivalMap | None:
    """Peak-brightness time for every pixel in one ping. None if there is no reference frame or no frames."""
    if win.before is None or len(win.frames) < 3:
        return None
    ref = read(clip, win.before)
    if ref is None:
        return None
    ref_v = value(ref)
    h, w = ref_v.shape
    best = np.full((h, w), -32768, np.int16)
    best_i = np.full((h, w), -1, np.int32)
    before_best = np.zeros((h, w), np.int16)
    after_best = np.zeros((h, w), np.int16)
    best_hsv = np.zeros((h, w, 3), np.uint8) if settings is not None else None
    prev = np.zeros((h, w), np.int16)
    waiting = np.zeros((h, w), bool)          # pixels whose peak was the previous frame: fill in "after"
    times = []
    i = -1
    for f in win.frames:
        img = read(clip, f)
        if img is None:
            continue
        i += 1
        times.append(f["t"] - win.t)
        rise = value(img) - ref_v
        after_best[waiting] = rise[waiting]
        better = rise > best
        before_best[better] = prev[better]
        best[better] = rise[better]
        best_i[better] = i
        if best_hsv is not None and better.any():
            best_hsv[better] = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[better]
        waiting = better
        prev = rise
    if i < 2:
        return None
    ts = np.array(times)
    n = len(ts)

    # Sub-frame refinement: parabola through (before, best, after).
    a, b, c = before_best.astype(float), best.astype(float), after_best.astype(float)
    den = a - 2 * b + c
    with np.errstate(divide="ignore", invalid="ignore"):
        off = np.where(den < 0, np.clip(0.5 * (a - c) / den, -0.5, 0.5), 0.0)
    inner = (best_i > 0) & (best_i < n - 1)
    off = np.where(inner, off, 0.0)
    idx = np.clip(best_i, 0, n - 1)
    step_up = np.diff(ts, append=ts[-1] + (ts[-1] - ts[-2]))     # time to the next frame
    step_dn = np.diff(ts, prepend=ts[0] - (ts[1] - ts[0]))      # time from the previous frame
    t = ts[idx] + np.where(off > 0, off * step_up[idx], off * step_dn[idx])

    ok = (best >= min_rise) & inner           # a peak at the window's edge is not a crossing
    if settings is not None:
        lo, hi = np.array(settings.hsv_low), np.array(settings.hsv_high)
        ok &= np.all((best_hsv >= lo) & (best_hsv <= hi), axis=2)
        for x, y, ww, hh in settings.ignore:
            s = float(clip.manifest.get("frameScale", 1.0))
            ok[int(y * s):int((y + hh) * s) + 1, int(x * s):int((x + ww) * s) + 1] = False
    if static is not None:
        ok &= ~static
    return ArrivalMap(np.where(ok, t, np.nan), best.astype(float), w, h)


def static_pixels(clip: Clip, samples: int = 24, min_turn_deg: float = 20.0, max_std: float = 3.0) -> np.ndarray | None:
    """Pixels that stay the same while the view turns: the cockpit frame, the HUD, struts. True = ignore.

    Uses frames spread through the clip whose headings differ by at least min_turn_deg; needs the clip to include
    some turning (it does in the station routine). None if there is not enough turning to tell.
    """
    picked, yaws = [], []
    for f in clip.frames[:: max(1, len(clip.frames) // (samples * 4))]:
        pose = clip.pose_at(f["t"])
        if pose is None:
            continue
        if all(abs((pose["yaw"] - y + 180) % 360 - 180) >= min_turn_deg for y in yaws):
            picked.append(f)
            yaws.append(pose["yaw"])
        if len(picked) >= samples:
            break
    if len(picked) < 4:
        return None
    stack = []
    for f in picked:
        img = read(clip, f)
        if img is not None:
            stack.append(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32))
    if len(stack) < 4:
        return None
    std = np.std(np.stack(stack), axis=0)
    mask = (std <= max_std).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))   # keep solid regions only
    return mask.astype(bool)
