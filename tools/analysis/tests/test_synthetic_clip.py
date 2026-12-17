"""Frames method, end to end on a made-up clip: a moon of Daymar's size, a car on it, one ping.

The frames are drawn from the true geometry: the shell meets the moon's surface on a circle, those points are
projected with the camera model and drawn in a cyan colour. reconstruct.py must put them back on the surface.
"""
import json

import cv2
import numpy as np

from surveyor import reconstruct, timeline
from surveyor.calibration import Calibration
from surveyor.geometry import project

R = 295.0           # km, about Daymar
H = 0.03            # camera 30 m up (a ship hovering; a car at 2 m sees the ground too edge-on for a small test)
SPEED = 400.0       # m/s
W, HT = 1280, 720
FPS = 15


def make_clip(folder, pose_jitter=0.0):
    (folder / "frames").mkdir(parents=True)
    pos = np.array([0.0, 0.0, R + H])            # north pole; world Z is up there
    pitch, roll, yaw, fov = -4.0, 0.0, 30.0, 55.0
    t_ping = 1.0
    frames, poses = [], []
    for i in range(int(4 * FPS)):
        t = i / FPS
        img = np.full((HT, W, 3), (40, 60, 70), np.uint8)       # dull brown ground
        dt = t - t_ping
        if dt > 0:
            rho = SPEED * dt / 1000.0
            # Shell (radius rho around pos) meets the moon (radius R around 0) on a circle at height zc.
            d = np.linalg.norm(pos)
            zc = (d * d + R * R - rho * rho) / (2 * d)
            if abs(zc) < R:
                rc = np.sqrt(R * R - zc * zc)
                a = np.linspace(0, 2 * np.pi, 4000, endpoint=False)
                pts = np.stack([rc * np.cos(a), rc * np.sin(a), np.full_like(a, zc)], axis=1)
                uv, depth = project(pos, pts, pitch, roll, yaw, fov, W, HT)
                ok = (depth > 0) & (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < HT)
                for u, v in uv[ok]:
                    img[int(v), int(u)] = (255, 220, 40)           # BGR cyan-ish
        name = f"frames/{i:06d}.png"                              # lossless, so the test is exact
        cv2.imwrite(str(folder / name), img)
        frames.append((i, t, name))
    for k in range(int(4 * 30)):
        t = k / 30
        poses.append((t, pos + np.random.normal(0, pose_jitter, 3)))
    (folder / "clip.json").write_text(json.dumps({"format": 1, "frameScale": 1.0, "gameWidth": W, "gameHeight": HT}))
    with (folder / "frames.csv").open("w") as f:
        f.write("index,t,file,width,height\n")
        for i, t, name in frames:
            f.write(f"{i},{t},{name},{W},{HT}\n")
    with (folder / "poses.csv").open("w") as f:
        f.write("t,gx,gy,gz,lx,ly,lz,container,pitch,yaw,roll,fov,flags\n")
        for t, p in poses:
            f.write(f"{t},,,,{p[0]},{p[1]},{p[2]},Daymar,{pitch},{yaw},{roll},{fov},0\n")
    (folder / "pings.csv").write_text(f"t,key\n{t_ping},Tab\n")
    mask = folder / "mask.json"
    mask.write_text(json.dumps({"hsv_low": [85, 150, 200], "hsv_high": [100, 255, 255]}))
    return mask


def test_reconstruct_puts_points_on_the_surface(tmp_path):
    mask = make_clip(tmp_path)
    summary = reconstruct.run(tmp_path, Calibration.constant_speed(SPEED), mask, method="frames", max_range_km=1.2)
    s = summary[0]
    assert s["points"] > 1000
    assert abs(s["radius_km_median"] - R) * 1000 < 0.5         # within half a metre of the surface
    assert s["spread_m_p5_p95"] < 3.0                           # pixel rounding only
    assert (tmp_path / "analysis" / "points.ply").exists()


def test_wrong_speed_shows_as_a_height_error(tmp_path):
    # Fired from the camera, every ray is scaled by the same factor when the speed is wrong, so the rebuilt ground
    # stays smooth but sits at the wrong height: 20% too fast puts it 20% of the camera's height too low.
    # The check is the camera's own height above the points (known when parked: about the vehicle's eye height).
    mask = make_clip(tmp_path)
    good = reconstruct.run(tmp_path, Calibration.constant_speed(SPEED), mask, method="frames", max_range_km=1.2)[0]
    bad = reconstruct.run(tmp_path, Calibration.constant_speed(SPEED * 1.2), mask, method="frames", max_range_km=1.2)[0]
    assert abs(good["camera_above_points_m"] - H * 1000) < 0.5
    assert abs(bad["camera_above_points_m"] - 1.2 * H * 1000) < 1.0


def test_timeline_roi_gives_the_speed(tmp_path):
    mask = make_clip(tmp_path)
    pos = np.array([0.0, 0.0, R + H])
    ang = 0.3 / R                                  # a ground point 300 m away along the surface
    best, best_p = None, None
    for b in np.radians(np.arange(-180, 180, 0.25)):
        p = np.array([R * np.sin(ang) * np.sin(b), R * np.sin(ang) * np.cos(b), R * np.cos(ang)])
        uv, depth = project(pos, p[None], -4.0, 0.0, 30.0, 55.0, W, HT)
        if depth[0] > 0 and (best is None or abs(uv[0, 0] - W / 2) < abs(best[0] - W / 2)):
            best, best_p = uv[0], p
    slant_m = float(np.linalg.norm(best_p - pos) * 1000)
    x, y = int(best[0]) - 3, int(best[1]) - 3
    r = timeline.run(tmp_path, mask, window=3.0, roi=[x, y, 6, 6], distance_m=slant_m)[0]
    assert r["roi_first_lit_s"] is not None
    # The shell reaches the point after slant/speed seconds; frames are 1/15 s apart, so allow one frame.
    assert abs(r["roi_first_lit_s"] - slant_m / SPEED) <= 1 / FPS + 1e-9
    assert abs(r["speed_m_s"] - SPEED) / SPEED < 0.15
    assert (tmp_path / "analysis" / "ping-0-sheet.jpg").exists()
