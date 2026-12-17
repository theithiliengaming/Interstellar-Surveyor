"""Rebuild ground points from a clip's pings.

    python -m surveyor.reconstruct CLIP --calib calibration.json [--mask mask.json] [--method arrival|frames]
    python -m surveyor.reconstruct CLIP --speed 400 [--delay 0.1] ...      (constant speed, for a first look)

Two methods:
  arrival (default)  per-pixel arrival time while the camera held still through the ping (arrival.py).
                     Pings fired while moving or turning are skipped. This is the accurate one.
  frames             reads the lit band off each frame with the colour mask; works on the move, but the band's
                     thickness blurs the depth.

The growth curve R(t) comes from surveyor.calibrate (--calib), or a constant --speed and --delay.

Writes, under CLIP/analysis/:
  points.ply   all points (km, the body's local frame), for CloudCompare / MeshLab / Blender
  points.csv   ping, t, x, y, z, lat, lon, radius_km
and prints, per ping, how many points it rebuilt, how much their height varies, and how far the camera sits above
them. A wrong R(t) does not make the ground bumpy, it moves it up or down: parked on flat ground, the camera's
height above the points must match the vehicle's eye height.

Assumes the ping is fired from the position r_DisplayInfo reports: record in first person.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from .arrival import arrival_map, static_pixels
from .calibration import Calibration
from .clip import Clip
from .geometry import ground_points, to_body
from .pings import windows
from .pulse import MaskSettings, mask, pixels


def run(clip_dir, calib: Calibration, mask_file=None, method="arrival", window=6.0, max_range_km=3.0,
        fov_axis="vertical", min_rise=30.0, step=1, still_deg=0.3, still_m=5.0, mask_cockpit=False):
    clip = Clip.load(clip_dir)
    settings = MaskSettings.load(mask_file) if mask_file else None
    scale = float(clip.manifest.get("frameScale", 1.0))
    out = Path(clip_dir) / "analysis"
    out.mkdir(exist_ok=True)
    static = static_pixels(clip) if mask_cockpit else None
    rows, summary = [], []
    for win in windows(clip, window, still_deg, still_m):
        if win.pose is None:
            summary.append({"ping": win.index, "points": 0, "note": "no pose when the ping fired"})
            continue
        origin = win.pose["pos"]
        if method == "arrival":
            if not win.still:
                summary.append({"ping": win.index, "points": 0, "note": f"skipped, {win.still_note}"})
                continue
            amap = arrival_map(clip, win, min_rise, settings, static)
            if amap is None:
                summary.append({"ping": win.index, "points": 0, "note": "not enough frames"})
                continue
            t_map = amap.t[::step, ::step]
            ys, xs = np.nonzero(~np.isnan(t_map))
            ts = t_map[ys, xs]
            xs, ys = xs * step, ys * step
            radius = calib.radius_km(ts)
            good = ~np.isnan(radius) & (radius <= max_range_km)
            pts = ground_points(xs[good].astype(float), ys[good].astype(float), amap.width, amap.height,
                                win.pose, origin, radius[good], fov_axis)
            t_kept = ts[good]
        else:
            ms = settings or MaskSettings()
            ref = cv2.imread(str(clip.frame_path(win.before))) if win.before else None
            pts_l, t_l = [], []
            for f in win.frames:
                r = calib.radius_km(f["t"] - win.t)
                if np.isnan(r) or r > max_range_km:
                    continue
                pose = clip.pose_at(f["t"])
                img = cv2.imread(str(clip.frame_path(f)))
                if pose is None or img is None:
                    continue
                m = mask(img, ms, ref, scale)
                if static is not None:
                    m[static] = 0
                px, py = pixels(m, max(step, ms.step))
                if len(px):
                    pts_l.append(ground_points(px, py, f["width"], f["height"], pose, origin, float(r), fov_axis))
                    t_l.append(np.full(len(px), f["t"] - win.t))
            pts = np.concatenate(pts_l) if pts_l else np.zeros((0, 3))
            t_kept = np.concatenate(t_l) if t_l else np.zeros(0)
        ok = ~np.isnan(pts).any(axis=1)
        pts, t_kept = pts[ok], t_kept[ok]
        if len(pts) == 0:
            summary.append({"ping": win.index, "points": 0, "note": "no lit pixels found"})
            continue
        b = to_body(pts)
        rows.extend((win.index, t, *p, *bb) for t, p, bb in zip(t_kept, pts, b))
        r = b[:, 2]
        summary.append({"ping": win.index, "points": int(len(r)), "radius_km_median": float(np.median(r)),
                        "spread_m_p5_p95": float((np.percentile(r, 95) - np.percentile(r, 5)) * 1000),
                        "camera_above_points_m": float((np.linalg.norm(origin) - np.median(r)) * 1000),
                        "note": win.still_note})

    with (out / "points.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["ping", "t", "x", "y", "z", "lat", "lon", "radius_km"])
        w.writerows(rows)
    write_ply(out / "points.ply", np.array([r[2:5] for r in rows], float).reshape(-1, 3))
    return summary


def write_ply(path: Path, pts: np.ndarray):
    with path.open("w") as fh:
        fh.write(f"ply\nformat ascii 1.0\nelement vertex {len(pts)}\nproperty double x\nproperty double y\n"
                 f"property double z\nend_header\n")
        np.savetxt(fh, pts, fmt="%.6f")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--calib", help="R(t) from surveyor.calibrate")
    g.add_argument("--speed", type=float, help="constant ping speed, m/s")
    ap.add_argument("--delay", type=float, default=0.0, help="with --speed: seconds from key press to the ping leaving")
    ap.add_argument("--method", default="arrival", choices=["arrival", "frames"])
    ap.add_argument("--mask", help="mask settings JSON (colour range and ignore boxes)")
    ap.add_argument("--window", type=float, default=6.0)
    ap.add_argument("--max-range-km", type=float, default=3.0)
    ap.add_argument("--min-rise", type=float, default=30.0, help="brightness rise that counts as lit (0-255)")
    ap.add_argument("--step", type=int, default=1, help="use every Nth pixel (faster, fewer points)")
    ap.add_argument("--still-deg", type=float, default=0.3, help="max camera turn during a ping")
    ap.add_argument("--still-m", type=float, default=5.0, help="max movement during a ping")
    ap.add_argument("--mask-cockpit", action="store_true",
                    help="ignore pixels that stay the same while turning (frames method; can hide plain ground)")
    ap.add_argument("--fov-axis", default="vertical", choices=["vertical", "horizontal", "diagonal"])
    a = ap.parse_args(argv)
    cal = Calibration.load(a.calib) if a.calib else Calibration.constant_speed(a.speed, a.delay)
    print(cal.describe())
    for s in run(a.clip, cal, a.mask, a.method, a.window, a.max_range_km, a.fov_axis, a.min_rise, a.step,
                 a.still_deg, a.still_m, a.mask_cockpit):
        if s["points"]:
            print(f"ping {s['ping']}: {s['points']} points, height spread {s['spread_m_p5_p95']:.1f} m (5th-95th "
                  f"percentile), camera {s['camera_above_points_m']:.1f} m above them; {s['note']}")
        else:
            print(f"ping {s['ping']}: {s['note']}")


if __name__ == "__main__":
    main()
