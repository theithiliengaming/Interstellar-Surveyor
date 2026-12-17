import numpy as np

from surveyor.geometry import from_camera_axes, ground_points, pixel_rays, project, to_body, to_camera_axes

ANGLES = [(0, 0, 0), (10, 0, 0), (0, 0, 35), (0, 15, 0), (-20, 5, 120), (33, -40, -170)]


def test_camera_axes_round_trip():
    v = np.array([[1.3, -0.4, 2.2], [0.0, 1.0, 0.0]])
    for p, r, y in ANGLES:
        np.testing.assert_allclose(from_camera_axes(to_camera_axes(v, p, r, y), p, r, y), v, atol=1e-12)


def test_camera_axes_known_case():
    # Yaw only: world +Y (north) seen from a camera turned 90 degrees. ScreenProjection rotates by -yaw, so
    # x = -sin(-90) = 1: north is to the camera's right, i.e. positive yaw turns the camera to the left.
    # (The C# tests check the full rotation against Co-Driver's own code.)
    out = to_camera_axes(np.array([0.0, 1.0, 0.0]), 0, 0, 90)
    np.testing.assert_allclose(out, [1.0, 0.0, 0.0], atol=1e-12)


def test_pixel_ray_projects_back():
    w, h = 2560, 1440
    pos = np.array([100.0, 200.0, 300.0])
    for px, py in [(0, 0), (1279.5, 719.5), (2000, 1100)]:
        d = pixel_rays(np.array([px]), np.array([py]), w, h, -12, 3, 47, 60)[0]
        uv, depth = project(pos, (pos + 0.8 * d)[None], -12, 3, 47, 60, w, h)
        assert depth[0] > 0
        np.testing.assert_allclose(uv[0], [px + 0.5, py + 0.5], atol=1e-6)


def test_flat_ground_from_a_car():
    w, h = 1920, 1080
    pose = {"pos": np.array([0, 0, 0.002]), "pitch": -10, "roll": 0, "yaw": 0, "fov": 60}
    r = 0.3
    ring = np.sqrt(r * r - 0.002 ** 2)
    a = np.radians([-20, 0, 15])
    truth = np.stack([ring * np.sin(a), ring * np.cos(a), np.zeros(3)], axis=1)
    uv, _ = project(pose["pos"], truth, -10, 0, 0, 60, w, h)
    p = ground_points(uv[:, 0] - 0.5, uv[:, 1] - 0.5, w, h, pose, pose["pos"], r)
    np.testing.assert_allclose(p, truth, atol=1e-9)


def test_to_body():
    np.testing.assert_allclose(to_body(np.array([[0, 295, 0]])), [[0, 90, 295]], atol=1e-9)
