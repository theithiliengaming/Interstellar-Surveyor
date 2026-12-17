"""Milestone 1: rebuild ground points from the ping.

    python -m surveyor.reconstruct CLIP --speed M_PER_S [--delay S] [--mask mask.json] [--window 6] [--max-range-km 2]

For every frame after a ping: find the pulse pixels, take the camera pose at that frame, the ping's origin (the
position when the key was pressed, plus --delay), and the shell's radius (speed x time since it fired). Each pixel's
ray meets the shell at a ground point. Writes, under CLIP/analysis/:
  points.ply   all points, for MeshLab / CloudCompare / Blender (km, local frame)
  points.csv   ping, dt, x, y, z, lat, lon, radius_km
and prints how flat each ping's points are (on flat ground the radius from the body's centre should barely vary).

Checking the speed: fired from the camera, a wrong speed scales every distance by the same factor, so the ground
still looks smooth but sits at the wrong height. Parked on flat ground, "camera N m above them" should match the
vehicle's eye height; if it reads 20% high, the speed is 20% too fast.

Assumes the ping is fired from the position r_DisplayInfo reports. Record in first person so the camera and the
ship are in the same place.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from .clip import Clip
from .geometry import ground_points, to_body
from .pulse import MaskSettings, mask, pixels


def run(clip_dir, speed_m_s, delay_s=0.0, mask_file=None, window=6.0, max_range_km=2.0, fov_axis="vertical"):
    clip = Clip.load(clip_dir)
    settings = MaskSettings.load(mask_file)
    scale = float(clip.manifest.get("frameScale", 1.0))
    out = Path(clip_dir) / "analysis"
    out.mkdir(exist_ok=True)
    all_rows, summary = [], []
    for n, tp in enumerate(clip.pings):
        t_fire = tp + delay_s
        origin_pose = clip.pose_at(t_fire)
        if origin_pose is None:
            summary.append({"ping": n, "points": 0, "note": "no pose when the ping fired"})
            continue
        before = [f for f in clip.frames if f["t"] < tp]
        ref = cv2.imread(str(clip.frame_path(before[-1]))) if before else None
        pts_ping = []
        for f in clip.frames:
            dt = f["t"] - t_fire
            if dt <= 0 or dt > window:
                continue
            radius = speed_m_s * dt / 1000.0
            if radius > max_range_km:
                break
            pose = clip.pose_at(f["t"])
            img = cv2.imread(str(clip.frame_path(f)))
            if pose is None or img is None:
                continue
            m = mask(img, settings, ref, scale)
            px, py = pixels(m, settings.step)
            if len(px) == 0:
                continue
            # Saved frames may be scaled down; the projection scales with the image, so use the saved size.
            p = ground_points(px, py, f["width"], f["height"], pose, origin_pose["pos"], radius, fov_axis)
            p = p[~np.isnan(p).any(axis=1)]
            if len(p) == 0:
                continue
            b = to_body(p)
            for (x, y, z), (lat, lon, r) in zip(p, b):
                all_rows.append((n, dt, x, y, z, lat, lon, r))
            pts_ping.append(b[:, 2])
        if pts_ping:
            r = np.concatenate(pts_ping)
            cam_r = float(np.linalg.norm(origin_pose["pos"]))
            summary.append({"ping": n, "points": len(r), "radius_km_median": float(np.median(r)),
                            "spread_m_p5_p95": float((np.percentile(r, 95) - np.percentile(r, 5)) * 1000),
                            "camera_above_points_m": float((cam_r - np.median(r)) * 1000)})
        else:
            summary.append({"ping": n, "points": 0, "note": "no pulse pixels found"})

    with (out / "points.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["ping", "dt", "x", "y", "z", "lat", "lon", "radius_km"])
        w.writerows(all_rows)
    write_ply(out / "points.ply", np.array([r[2:5] for r in all_rows]).reshape(-1, 3))
    return summary


def write_ply(path: Path, pts: np.ndarray):
    with path.open("w") as fh:
        fh.write(f"ply\nformat ascii 1.0\nelement vertex {len(pts)}\nproperty double x\nproperty double y\nproperty double z\nend_header\n")
        for x, y, z in pts:
            fh.write(f"{x:.6f} {y:.6f} {z:.6f}\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip")
    ap.add_argument("--speed", type=float, required=True, help="ping expansion speed, m/s (from surveyor.timeline)")
    ap.add_argument("--delay", type=float, default=0.0, help="seconds from key press to the ping leaving the ship")
    ap.add_argument("--mask", help="mask settings JSON")
    ap.add_argument("--window", type=float, default=6.0)
    ap.add_argument("--max-range-km", type=float, default=2.0)
    ap.add_argument("--fov-axis", default="vertical", choices=["vertical", "horizontal", "diagonal"])
    a = ap.parse_args(argv)
    for s in run(a.clip, a.speed, a.delay, a.mask, a.window, a.max_range_km, a.fov_axis):
        if s["points"]:
            print(f"ping {s['ping']}: {s['points']} points, median radius {s['radius_km_median']:.4f} km, "
                  f"spread {s['spread_m_p5_p95']:.1f} m (5th-95th percentile), "
                  f"camera {s['camera_above_points_m']:.1f} m above them")
        else:
            print(f"ping {s['ping']}: {s['note']}")


if __name__ == "__main__":
    main()
