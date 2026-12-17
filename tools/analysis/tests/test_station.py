"""A made-up survey station: hovering over hilly ground on a Daymar-sized moon, holding still through each ping.

The ping is drawn the way it is expected to look: a bright band (about 15 m thick) on the ground where the shell
is, growing along a curve that is NOT constant speed (it leaves the ship 0.1 s after the key press and speeds up).
Markers are real ground points saved as a Co-Driver route file. The tests check that:
  * calibrate recovers the growth curve from the markers,
  * the per-pixel arrival method rebuilds the hills (not just a flat sphere) to within a few metres,
  * a ping fired while turning is skipped.
"""
import json

import cv2
import numpy as np
import pytest

from surveyor import calibrate, reconstruct
from surveyor.calibration import Calibration
from surveyor.geometry import pixel_rays

R = 295.0                    # km
ALT = 0.25                   # camera 250 m above the base sphere
W, H = 480, 270
FPS = 30
PITCH, ROLL, YAW, FOV = -30.0, 0.0, 20.0, 60.0
BAND_M = 15.0


def true_radius(t):
    """Shell radius (km) t s after the key press: leaves at 0.1 s, 350 m/s, speeding up by 30 m/s^2."""
    tt = np.maximum(t - 0.1, 0)
    return 0.35 * tt + 0.03 * tt ** 2


def hills(p):
    """Height (km) of the ground above the base sphere at local points p: rolling hills up to about 40 m."""
    u = p[..., 0] / R * 295.0
    v = p[..., 1] / R * 295.0
    return 0.02 * (np.sin(u * 6.0) + np.cos(v * 5.0))


def trace(origin, dirs, max_km=3.0, step=0.01):
    """Distance along each ray to the hilly ground (NaN if none within max_km): march, then bisect."""
    n = len(dirs)
    s_hit = np.full(n, np.nan)
    prev_s = np.zeros(n)
    alive = np.ones(n, bool)
    s = 0.0
    while s < max_km and alive.any():
        s += step
        p = origin + dirs[alive] * s
        below = np.linalg.norm(p, axis=1) - R - hills(p) < 0
        idx = np.nonzero(alive)[0][below]
        lo, hi = np.full(len(idx), s - step), np.full(len(idx), s)
        for _ in range(20):
            mid = (lo + hi) / 2
            q = origin + dirs[idx] * mid[:, None]
            inside = np.linalg.norm(q, axis=1) - R - hills(q) < 0
            hi = np.where(inside, mid, hi)
            lo = np.where(inside, lo, mid)
        s_hit[idx] = hi
        alive[idx] = False
    return s_hit


def station_origin():
    # Over the equator on the +X side, where "up" is +X. The camera angles are world-frame (Co-Driver's), so
    # point the camera's world axes sensibly: yaw/pitch are applied in the local frame as Co-Driver does.
    return np.array([0.0, 0.0, R + ALT])          # north pole: world Z is up there, like the other tests


def render_clip(folder, turning_ping=False):
    (folder / "frames").mkdir(parents=True)
    origin = station_origin()
    ys, xs = np.mgrid[0:H, 0:W]
    dirs = pixel_rays(xs.ravel().astype(float), ys.ravel().astype(float), W, H, PITCH, ROLL, YAW, FOV)
    s = trace(origin, dirs).reshape(H, W)
    rng = np.random.default_rng(3)
    ground = rng.integers(40, 90, (H, W, 1)).astype(np.float32) * np.array([0.8, 0.9, 1.0], np.float32)
    ground = cv2.GaussianBlur(ground, (0, 0), 1.2).reshape(H, W, 3)
    sky = np.isnan(s)
    ground[sky] = (120, 90, 60)

    pings = [1.0]
    if turning_ping:
        pings.append(8.0)
    frames, t, i = [], 0.0, 0
    end = pings[-1] + 6.5
    while t < end:
        img = ground.copy()
        for tp in pings:
            dt = t - tp
            if 0 < dt < 6.0:
                band = np.exp(-(((s - true_radius(dt)) * 1000 / BAND_M) ** 2))
                band = np.nan_to_num(band)
                img += band[..., None] * np.array([200, 160, 20], np.float32)    # BGR: cyan glow
        name = f"frames/{i:06d}.png"
        cv2.imwrite(str(folder / name), np.clip(img, 0, 255).astype(np.uint8))
        frames.append((i, t, name))
        i += 1
        t += 1 / FPS

    with (folder / "frames.csv").open("w") as f:
        f.write("index,t,file,width,height\n")
        f.writelines(f"{i},{t},{n},{W},{H}\n" for i, t, n in frames)
    with (folder / "poses.csv").open("w") as f:
        f.write("t,gx,gy,gz,lx,ly,lz,container,pitch,yaw,roll,fov,flags\n")
        for k in range(int(end * 30) + 1):
            tt = k / 30
            yaw = YAW
            if turning_ping and tt > pings[1] - 0.5:
                yaw = YAW + 8.0 * (tt - (pings[1] - 0.5))           # turning through the second ping
            f.write(f"{tt},,,,{origin[0]},{origin[1]},{origin[2]},Daymar,{PITCH},{yaw},{ROLL},{FOV},0\n")
    (folder / "pings.csv").write_text("t,key\n" + "".join(f"{tp},Tab\n" for tp in pings))
    (folder / "clip.json").write_text(json.dumps({"format": 1, "frameScale": 1.0, "gameWidth": W, "gameHeight": H}))

    # Markers: real ground points spread over the view, saved as a Co-Driver route file.
    pick = [(60, 230), (150, 200), (240, 170), (330, 150), (400, 120), (120, 110), (300, 95), (200, 80), (440, 200)]
    pts = []
    for x, y in pick:
        if not np.isnan(s[y, x]):
            pts.append(origin + dirs[y * W + x] * s[y, x])
    route = {"formatVersion": 1, "kind": "route-layer", "name": "test markers",
             "frame": {"container": "OOC_Stanton_2b_Daymar"},
             "points": [{"id": f"m{k}", "name": f"marker {k}", "localKm": list(map(float, p))} for k, p in enumerate(pts)]}
    (folder / "markers.route.json").write_text(json.dumps(route))
    (folder / "mask.json").write_text(json.dumps({"hsv_low": [80, 80, 100], "hsv_high": [110, 255, 255]}))
    return s, origin, dirs


@pytest.fixture(scope="module")
def station(tmp_path_factory):
    folder = tmp_path_factory.mktemp("station")
    s, origin, dirs = render_clip(folder, turning_ping=True)
    return folder, s, origin, dirs


def test_calibrate_recovers_the_growth_curve(station):
    folder, *_ = station
    cal, found, dropped = calibrate.run([folder], folder / "markers.route.json", log=lambda *_: None)
    assert len(found) >= 6
    ts = np.linspace(cal.valid_t[0], cal.valid_t[1], 20)
    err_m = np.abs(cal.radius_km(ts) - true_radius(ts)) * 1000
    assert np.nanmax(err_m) < 4.0, cal.describe()


def test_arrival_rebuilds_the_hills(station):
    folder, s, origin, dirs = station
    cal = Calibration.load(folder / "analysis" / "calibration.json") if (folder / "analysis" / "calibration.json").exists() \
        else calibrate.run([folder], folder / "markers.route.json", log=lambda *_: None)[0]
    summary = reconstruct.run(folder, cal, folder / "mask.json", method="arrival", max_range_km=2.0, step=2)
    first = summary[0]
    assert first["points"] > 3000
    pts = np.loadtxt(folder / "analysis" / "points.csv", delimiter=",", skiprows=1)
    pts = pts[pts[:, 0] == 0][:, 2:5]
    # Height of each rebuilt point above the base sphere vs the true hills under it.
    err_m = (np.linalg.norm(pts, axis=1) - R - hills(pts)) * 1000
    assert np.median(np.abs(err_m)) < 2.0
    assert np.percentile(np.abs(err_m), 95) < 8.0
    # And they really are hills: the rebuilt heights vary by tens of metres.
    h = (np.linalg.norm(pts, axis=1) - R) * 1000
    assert np.percentile(h, 95) - np.percentile(h, 5) > 20


def test_ping_while_turning_is_skipped(station):
    folder, *_ = station
    summary = reconstruct.run(folder, Calibration([0.0, 0.35], [0.1, 6.0]), folder / "mask.json", method="arrival",
                              max_range_km=2.0, step=4)
    second = summary[1]
    assert second["points"] == 0 and "turned" in second["note"]
