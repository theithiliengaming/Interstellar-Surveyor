"""Fit the ping's growth curve from ground markers.

    python -m surveyor.calibrate CLIP [CLIP ...] --markers my-markers.route.json [--out calibration.json]

Park (or hover) where several markers are in view at different distances, hold still, and ping. Markers are a
Co-Driver route file: route points you logged by driving to them, so their positions are exact. The more markers
and the wider their spread of distances, the better: near ones fix the start, far ones the speed, and a spread in
between shows whether the ping speeds up or slows down.

Prints every crossing, drops outliers (a marker hidden behind a rock never lights at the right moment), and saves
the fitted R(t) for surveyor.reconstruct --calib.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from .calibration import Calibration
from .clip import Clip
from .markers import crossings, load_route
from .pings import windows


def run(clips, markers_file, degree=2, window=6.0, min_rise=30.0, still_deg=0.3, still_m=5.0, out=None, log=print):
    markers = load_route(markers_file)
    if not markers:
        raise SystemExit(f"no points with localKm in {markers_file}")
    found = []
    for c in clips:
        clip = Clip.load(c)
        for win in windows(clip, window, still_deg, still_m):
            if not win.still:
                log(f"{Path(c).name} ping {win.index}: skipped, {win.still_note}")
                continue
            for x in crossings(clip, win, markers, min_rise=min_rise):
                found.append(x)
                log(f"{Path(c).name} ping {x.ping}: {x.marker:<20} "
                    f"{x.distance_km * 1000:8.1f} m at +{x.t:.3f} s (rise {x.rise:.0f})")
    if len(found) < 2:
        raise SystemExit("fewer than two marker crossings found: check the markers are on screen and lit")
    t = np.array([x.t for x in found])
    d = np.array([x.distance_km for x in found])
    keep = np.ones(len(t), bool)
    for _ in range(3):        # drop crossings far off the curve, then refit
        cal = Calibration.fit(t[keep], d[keep], degree)
        resid = np.abs(d - np.polynomial.polynomial.polyval(t, cal.coeffs)) * 1000
        limit = max(3 * (cal.rms_m or 0), 5.0)
        new_keep = resid <= limit
        if new_keep.sum() < 2 or (new_keep == keep).all():
            break
        keep = new_keep
    dropped = [x for x, k in zip(found, keep) if not k]
    for x in dropped:
        log(f"dropped {x.marker} (ping {x.ping}): off the curve")
    cal = Calibration.fit(t[keep], d[keep], degree, note=f"{len(clips)} clip(s), markers {Path(markers_file).name}")
    log(cal.describe())
    out = Path(out) if out else Path(clips[0]) / "analysis" / "calibration.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    cal.save(out)
    log(f"saved {out}")
    return cal, found, dropped


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clips", nargs="+")
    ap.add_argument("--markers", required=True, help="Co-Driver route file with the markers' localKm")
    ap.add_argument("--degree", type=int, default=2, help="1 = constant speed, 2 = speeding up or slowing down")
    ap.add_argument("--window", type=float, default=6.0)
    ap.add_argument("--min-rise", type=float, default=30.0, help="brightness rise that counts as lit (0-255)")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    run(a.clips, a.markers, a.degree, a.window, a.min_rise, out=a.out)


if __name__ == "__main__":
    main()
