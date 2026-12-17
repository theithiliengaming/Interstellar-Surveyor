"""Ground markers with known positions, used as a stopwatch for the ping.

Markers come from a Co-Driver route file (`routes/<id>.route.json`: points with `localKm`), so any route point you
logged by driving to it, outposts, or gates can be used. Each marker is put on screen with the recorded camera
pose; the moment the ping's crest crosses that spot (the brightness peak, interpolated between frames) is when
the shell's radius equalled the marker's distance from the ship.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .clip import Clip
from .geometry import project
from .pings import PingWindow, read, value


@dataclass
class Marker:
    name: str
    local_km: np.ndarray


@dataclass
class Crossing:
    ping: int
    marker: str
    t: float                 # seconds after the key press
    distance_km: float       # marker to ping origin
    rise: float              # brightness rise at the peak (how clearly it lit)
    pixel: tuple[float, float]


def load_route(path) -> list[Marker]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for i, p in enumerate(d.get("points", [])):
        if p.get("localKm") and len(p["localKm"]) == 3:
            out.append(Marker(p.get("name") or p.get("id") or f"point {i + 1}", np.array(p["localKm"], float)))
    return out


def peak_time(ts: list[float], ys: list[float]) -> tuple[float, float, int]:
    """Time of the highest value, refined with a parabola through the peak and its neighbours."""
    y = np.asarray(ys, float)
    i = int(np.argmax(y))
    t = ts[i]
    if 0 < i < len(y) - 1:
        a, b, c = y[i - 1], y[i], y[i + 1]
        den = a - 2 * b + c
        if den < 0:
            off = float(np.clip(0.5 * (a - c) / den, -0.5, 0.5))
            step = ts[i + 1] - ts[i] if off > 0 else ts[i] - ts[i - 1]
            t = ts[i] + off * step
    return t, float(y[i]), i


def crossings(clip: Clip, win: PingWindow, markers: list[Marker], radius_px: int = 1,
              min_rise: float = 30.0) -> list[Crossing]:
    if win.before is None or win.pose is None or not win.frames:
        return []
    ref = read(clip, win.before)
    if ref is None:
        return []
    ref_v = value(ref)
    h, w = ref_v.shape
    origin = win.pose["pos"]
    series = {m.name: ([], [], []) for m in markers}
    for f in win.frames:
        pose = clip.pose_at(f["t"])
        img = read(clip, f)
        if pose is None or img is None:
            continue
        rise = value(img) - ref_v
        uv, depth = project(pose["pos"], np.stack([m.local_km for m in markers]), pose["pitch"], pose["roll"],
                            pose["yaw"], pose["fov"], f["width"], f["height"])
        for m, (u, v), z in zip(markers, uv, depth):
            if not (z > 0 and 0 <= u < w and 0 <= v < h):
                continue
            x0, y0 = int(round(u - 0.5)), int(round(v - 0.5))
            patch = rise[max(0, y0 - radius_px):y0 + radius_px + 1, max(0, x0 - radius_px):x0 + radius_px + 1]
            ts, ys, px = series[m.name]
            ts.append(f["t"] - win.t)
            # The mean of a small patch, not its max: the max would catch the crest on neighbouring ground
            # (nearer or farther) and blur the moment it crosses the marker itself.
            ys.append(float(patch.mean()))
            px.append((u, v))
    out = []
    for m in markers:
        ts, ys, px = series[m.name]
        if len(ts) < 3:
            continue
        t, peak, i = peak_time(ts, ys)
        if peak < min_rise or i == 0 or i == len(ts) - 1:
            continue          # never clearly lit, or the peak is at the edge of the window (not a crossing)
        out.append(Crossing(win.index, m.name, t, float(np.linalg.norm(m.local_km - origin)), peak, px[i]))
    return out
