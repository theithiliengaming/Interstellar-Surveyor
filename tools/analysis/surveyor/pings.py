"""Shared per-ping helpers: the frames around a ping, whether the camera held still, and brightness rise."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .clip import Clip


@dataclass
class PingWindow:
    index: int
    t: float                    # clip time of the key press
    before: dict | None         # last frame before the key press (the "nothing lit yet" reference)
    frames: list[dict]          # frames from the key press to t + window
    still: bool
    still_note: str
    pose: dict | None           # pose at the key press


def windows(clip: Clip, window: float = 6.0, still_deg: float = 0.3, still_m: float = 5.0) -> list[PingWindow]:
    out = []
    for n, tp in enumerate(clip.pings):
        before = [f for f in clip.frames if f["t"] < tp]
        frames = [f for f in clip.frames if tp <= f["t"] <= tp + window]
        ok, note = held_still(clip, tp - 0.2, tp + window, still_deg, still_m)
        out.append(PingWindow(n, tp, before[-1] if before else None, frames, ok, note, clip.pose_at(tp)))
    return out


def held_still(clip: Clip, t0: float, t1: float, max_deg: float, max_m: float) -> tuple[bool, str]:
    """Did the camera stay put (position and angles) between t0 and t1?"""
    sel = (clip.pose_t >= t0) & (clip.pose_t <= t1)
    if sel.sum() < 2:
        return False, "too few pose readings"
    pos = clip.pose_local[sel]
    ang = clip.pose_angles[sel][:, :3]
    if np.isnan(pos).all():
        return False, "no local position"
    moved_m = float(np.nanmax(np.linalg.norm(pos - np.nanmedian(pos, axis=0), axis=1)) * 1000)
    d = (ang - ang[0] + 180.0) % 360.0 - 180.0
    turned = float(np.nanmax(np.abs(d)))
    if moved_m > max_m:
        return False, f"moved {moved_m:.1f} m"
    if turned > max_deg:
        return False, f"turned {turned:.2f} deg"
    return True, f"still (moved {moved_m:.1f} m, turned {turned:.2f} deg)"


def value(img_bgr: np.ndarray) -> np.ndarray:
    """Brightness channel (HSV V) as int16, so rises can be negative."""
    return img_bgr.max(axis=2).astype(np.int16)


def read(clip: Clip, frame: dict) -> np.ndarray | None:
    return cv2.imread(str(clip.frame_path(frame)))
