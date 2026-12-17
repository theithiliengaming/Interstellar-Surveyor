"""Reads a clip written by Surveyor.Recorder (see docs/CLIP-FORMAT.md)."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(v: str):
    return float(v) if v not in ("", None) else np.nan


@dataclass
class Clip:
    folder: Path
    manifest: dict
    frames: list[dict]
    pings: list[float]
    notes: list[tuple[float, str]]
    pose_t: np.ndarray
    pose_local: np.ndarray            # (N, 3) km, NaN where not read
    pose_global: np.ndarray
    pose_angles: np.ndarray           # (N, 4): pitch, roll, yaw, fov
    containers: list[str] = field(default_factory=list)

    @staticmethod
    def load(folder) -> "Clip":
        folder = Path(folder)
        manifest = json.loads((folder / "clip.json").read_text(encoding="utf-8"))
        frames = _read_csv(folder / "frames.csv")
        for fr in frames:
            fr["index"] = int(fr["index"])
            fr["t"] = float(fr["t"])
            fr["width"] = int(fr["width"])
            fr["height"] = int(fr["height"])
        poses = sorted(_read_csv(folder / "poses.csv"), key=lambda r: float(r["t"]))
        t = np.array([float(r["t"]) for r in poses])
        loc = np.array([[_num(r["lx"]), _num(r["ly"]), _num(r["lz"])] for r in poses]).reshape(-1, 3)
        glo = np.array([[_num(r["gx"]), _num(r["gy"]), _num(r["gz"])] for r in poses]).reshape(-1, 3)
        ang = np.array([[_num(r["pitch"]), _num(r["roll"]), _num(r["yaw"]), _num(r["fov"])] for r in poses]).reshape(-1, 4)
        pings = [float(r["t"]) for r in _read_csv(folder / "pings.csv")]
        notes = [(float(r["t"]), r["text"]) for r in _read_csv(folder / "notes.csv")]
        return Clip(folder, manifest, frames, pings, notes, t, loc, glo, ang, [r.get("container", "") for r in poses])

    def frame_path(self, frame: dict) -> Path:
        return self.folder / frame["file"]

    def pose_at(self, t: float, max_gap: float = 0.25) -> dict | None:
        """Camera pose at clip time t, interpolated between the readings either side.

        Returns None if the nearest readings are more than max_gap seconds away or have no local position.
        Angles are unwrapped before interpolating so 359 -> 1 degrees passes through 0.
        """
        if len(self.pose_t) == 0:
            return None
        i = int(np.searchsorted(self.pose_t, t))
        lo, hi = max(i - 1, 0), min(i, len(self.pose_t) - 1)
        if min(abs(self.pose_t[lo] - t), abs(self.pose_t[hi] - t)) > max_gap:
            return None
        if hi == lo or self.pose_t[hi] == self.pose_t[lo]:
            w = 0.0
        else:
            w = float(np.clip((t - self.pose_t[lo]) / (self.pose_t[hi] - self.pose_t[lo]), 0, 1))
        pos = self.pose_local[lo] * (1 - w) + self.pose_local[hi] * w
        if np.isnan(pos).any():
            return None
        a0, a1 = self.pose_angles[lo], self.pose_angles[hi]
        d = (a1 - a0 + 180.0) % 360.0 - 180.0
        d[3] = a1[3] - a0[3]                  # FOV is not an angle that wraps
        ang = a0 + d * w
        if np.isnan(ang[:3]).any() or np.isnan(ang[3]):
            return None
        return {"pos": pos, "pitch": ang[0], "roll": ang[1], "yaw": ang[2], "fov": ang[3],
                "container": self.containers[lo] if self.containers else ""}
