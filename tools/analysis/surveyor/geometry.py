"""Ping geometry in numpy: the same camera model as src/Surveyor.Core/PingGeometry.cs.

Camera axes are X right, Y forward, Z up (Co-Driver's ScreenProjection). Positions are km in the zone's local
frame (the body's own frame, centred on it). FOV is vertical unless told otherwise.
"""
from __future__ import annotations

import numpy as np


def focal_length(fov_deg: float, width: int, height: int, axis: str = "vertical") -> float:
    span = {"horizontal": width, "diagonal": float(np.hypot(width, height))}.get(axis, height)
    return span / 2.0 / np.tan(np.radians(fov_deg) / 2.0)


def _rot(pitch, roll, yaw):
    c, b, a = -np.radians(pitch), -np.radians(roll), -np.radians(yaw)
    return a, b, c


def to_camera_axes(v: np.ndarray, pitch: float, roll: float, yaw: float) -> np.ndarray:
    """World vectors (..., 3) to camera axes; matches ScreenProjection.ToCameraAxes."""
    a, b, c = _rot(pitch, roll, yaw)
    x, y, z = v[..., 0], v[..., 1], v[..., 2]
    x1 = x * np.cos(a) - y * np.sin(a)
    y1 = x * np.sin(a) + y * np.cos(a)
    z1 = z
    x2 = x1 * np.cos(b) + z1 * np.sin(b)
    z2 = -x1 * np.sin(b) + z1 * np.cos(b)
    y2 = y1
    y3 = y2 * np.cos(c) - z2 * np.sin(c)
    z3 = y2 * np.sin(c) + z2 * np.cos(c)
    return np.stack([x2, y3, z3], axis=-1)


def from_camera_axes(v: np.ndarray, pitch: float, roll: float, yaw: float) -> np.ndarray:
    a, b, c = _rot(pitch, roll, yaw)
    x3, y3, z3 = v[..., 0], v[..., 1], v[..., 2]
    y2 = y3 * np.cos(c) + z3 * np.sin(c)
    z2 = -y3 * np.sin(c) + z3 * np.cos(c)
    x2 = x3
    x1 = x2 * np.cos(b) - z2 * np.sin(b)
    z1 = x2 * np.sin(b) + z2 * np.cos(b)
    y1 = y2
    x = x1 * np.cos(a) + y1 * np.sin(a)
    y = -x1 * np.sin(a) + y1 * np.cos(a)
    return np.stack([x, y, z1], axis=-1)


def project(cam_pos, target, pitch, roll, yaw, fov, width, height, axis="vertical"):
    """World points (N, 3) to pixel coordinates (N, 2) and depth (N,), like ScreenProjection.Project."""
    v = to_camera_axes(np.asarray(target, float) - np.asarray(cam_pos, float), pitch, roll, yaw)
    f = focal_length(fov, width, height, axis)
    depth = v[..., 1]
    with np.errstate(divide="ignore", invalid="ignore"):
        u = v[..., 0] / depth * f + width / 2.0
        w = -v[..., 2] / depth * f + height / 2.0
    return np.stack([u, w], axis=-1), depth


def pixel_rays(px, py, width, height, pitch, roll, yaw, fov, axis="vertical") -> np.ndarray:
    """Unit world directions (N, 3) through pixel centres."""
    f = focal_length(fov, width, height, axis)
    px = np.asarray(px, float)
    py = np.asarray(py, float)
    cam = np.stack([(px + 0.5 - width / 2.0) / f, np.ones_like(px), -(py + 0.5 - height / 2.0) / f], axis=-1)
    d = from_camera_axes(cam, pitch, roll, yaw)
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def ray_sphere(origin, dirs, centre, radius) -> np.ndarray:
    """Distance along each ray to the sphere (NaN on a miss). Camera inside: the far root; outside: the near one."""
    oc = np.asarray(origin, float) - np.asarray(centre, float)
    b = dirs @ oc
    c = oc @ oc - radius * radius
    disc = b * b - c
    s = np.sqrt(np.where(disc >= 0, disc, np.nan))
    near, far = -b - s, -b + s
    t = np.where(near > 0, near, np.where(far > 0, far, np.nan))
    return t


def ground_points(px, py, width, height, pose, ping_origin, radius_km, axis="vertical") -> np.ndarray:
    """Lit ground points (N, 3) for pulse pixels; rows are NaN where the ray cannot reach the shell."""
    d = pixel_rays(px, py, width, height, pose["pitch"], pose["roll"], pose["yaw"], pose["fov"], axis)
    t = ray_sphere(pose["pos"], d, ping_origin, radius_km)
    return np.asarray(pose["pos"], float) + d * t[:, None]


def to_body(p: np.ndarray) -> np.ndarray:
    """(lat deg, lon deg, radius km) of local-frame points."""
    r = np.linalg.norm(p, axis=-1)
    lat = np.degrees(np.arcsin(np.clip(p[..., 2] / r, -1, 1)))
    lon = np.degrees(np.arctan2(p[..., 1], p[..., 0]))
    return np.stack([lat, lon, r], axis=-1)
