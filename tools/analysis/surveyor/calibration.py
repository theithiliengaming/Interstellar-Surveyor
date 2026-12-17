"""The ping's growth curve R(t): how far the shell has reached, t seconds after the ping key was pressed.

Fitted from ground markers (see markers.py), not assumed. A polynomial in t covers a delay before the ping leaves
the ship (the constant term) and a shell that speeds up or slows down (the squared term):

    R(t) = c0 + c1 t + c2 t^2      (km, t in seconds after the key press)

Saved as JSON so one calibration can be reused for every clip made with the same ship and radar:

    {"model": "poly", "coeffs": [c0, c1, c2], "valid_t": [0.2, 4.5], "rms_m": 3.1, "points": 14, "note": "..."}
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class Calibration:
    coeffs: list[float]                       # lowest power first, km
    valid_t: list[float] = field(default_factory=lambda: [0.0, 1e9])
    rms_m: float | None = None
    points: int = 0
    model: str = "poly"
    note: str = ""

    def radius_km(self, t) -> np.ndarray:
        """Shell radius at t seconds after the key press. NaN outside the fitted range or before it leaves."""
        t = np.asarray(t, float)
        r = np.polynomial.polynomial.polyval(t, self.coeffs)
        lo, hi = self.valid_t
        return np.where((t >= lo) & (t <= hi) & (r > 0), r, np.nan)

    @staticmethod
    def constant_speed(speed_m_s: float, delay_s: float = 0.0) -> "Calibration":
        v = speed_m_s / 1000.0
        return Calibration([-v * delay_s, v], [delay_s, 1e9], note=f"constant {speed_m_s} m/s, delay {delay_s} s")

    @staticmethod
    def fit(t: np.ndarray, distance_km: np.ndarray, degree: int = 2, note: str = "") -> "Calibration":
        """Least-squares fit of distance against crossing time. Falls back to a straight line with few points."""
        t = np.asarray(t, float)
        d = np.asarray(distance_km, float)
        if len(t) < 2:
            raise ValueError("need at least two marker crossings to fit the ping's growth")
        degree = min(degree, len(t) - 1)
        if len(t) < 5:
            degree = min(degree, 1)          # a curve through 3-4 points is not to be trusted
        coeffs = np.polynomial.polynomial.polyfit(t, d, degree)
        resid = d - np.polynomial.polynomial.polyval(t, coeffs)
        return Calibration([float(c) for c in coeffs], [float(t.min()), float(t.max())],
                           float(np.sqrt(np.mean(resid ** 2)) * 1000), len(t), note=note)

    def save(self, path) -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @staticmethod
    def load(path) -> "Calibration":
        return Calibration(**json.loads(Path(path).read_text(encoding="utf-8")))

    def describe(self) -> str:
        c = list(self.coeffs) + [0.0] * (3 - len(self.coeffs))
        speed = c[1] * 1000
        s = f"R(t) = {c[0] * 1000:+.1f} m {speed:+.1f} m/s*t"
        if abs(c[2]) > 0:
            s += f" {c[2] * 1000:+.2f} m/s^2*t^2"
        if c[1] > 0:
            s += f"  (leaves the ship about {max(0.0, -c[0] / c[1]):.2f} s after the key press)"
        if self.rms_m is not None:
            s += f"; fit error {self.rms_m:.1f} m RMS over {self.points} crossings, t {self.valid_t[0]:.2f}-{self.valid_t[1]:.2f} s"
        return s
