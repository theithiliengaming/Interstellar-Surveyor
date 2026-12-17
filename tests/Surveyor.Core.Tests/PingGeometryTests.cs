using Surveyor.Core;
using Uplink.Contracts;
using Uplink.Navigation;
using Xunit;

namespace Surveyor.Core.Tests;

public class PingGeometryTests
{
    private static readonly (double Pitch, double Roll, double Yaw)[] Angles =
    [
        (0, 0, 0), (10, 0, 0), (0, 0, 35), (0, 15, 0), (-20, 5, 120), (33, -40, -170), (80, 10, 270),
    ];

    [Fact]
    public void ToCameraAxes_matches_CoDriver()
    {
        var v = new Vec3(1.3, -0.4, 2.2);
        foreach (var (p, r, y) in Angles)
        {
            Vec3 ours = PingGeometry.ToCameraAxes(v, p, r, y);
            Vec3 theirs = ScreenProjection.ToCameraAxes(v, p, r, y);
            Close(theirs, ours, 1e-12);
        }
    }

    [Fact]
    public void FromCameraAxes_undoes_ToCameraAxes()
    {
        var v = new Vec3(-0.7, 3.1, 0.25);
        foreach (var (p, r, y) in Angles)
            Close(v, PingGeometry.FromCameraAxes(PingGeometry.ToCameraAxes(v, p, r, y), p, r, y), 1e-12);
    }

    [Fact]
    public void PixelRay_lands_back_on_the_pixel_through_CoDrivers_projection()
    {
        const int w = 2560, h = 1440;
        var cam = new CameraPose(new Vec3(100, 200, 300), PitchDeg: -12, RollDeg: 3, YawDeg: 47, FovDeg: 60);
        foreach (var (px, py) in new[] { (0.0, 0.0), (1279.5, 719.5), (2000.0, 1100.0), (37.0, 1400.0) })
        {
            Vec3 dir = PingGeometry.PixelRay(px, py, w, h, cam);
            Vec3 target = PingGeometry.Add(cam.PositionKm, PingGeometry.Scale(dir, 0.8));
            ScreenPoint sp = ScreenProjection.Project(cam.PositionKm, target, cam.PitchDeg, cam.RollDeg, cam.YawDeg, cam.FovDeg, w, h);
            Assert.True(sp.InFront);
            Assert.Equal(px + 0.5, sp.X, 6);
            Assert.Equal(py + 0.5, sp.Y, 6);
        }
    }

    [Fact]
    public void RaySphere_from_the_centre_is_the_radius()
    {
        var o = new Vec3(5, 5, 5);
        Assert.Equal(0.25, PingGeometry.RaySphere(o, PingGeometry.Normalise(new Vec3(1, 2, -1)), o, 0.25)!.Value, 12);
    }

    [Fact]
    public void RaySphere_misses_and_behind()
    {
        // Sphere ahead but off to the side: miss.
        Assert.Null(PingGeometry.RaySphere(new Vec3(0, 0, 0), new Vec3(0, 1, 0), new Vec3(5, 10, 0), 1));
        // Sphere wholly behind the camera.
        Assert.Null(PingGeometry.RaySphere(new Vec3(0, 0, 0), new Vec3(0, 1, 0), new Vec3(0, -10, 0), 1));
    }

    [Fact]
    public void GroundPoint_recovers_flat_ground_seen_from_a_car()
    {
        // Camera 2 m above flat ground (the z = 0 plane, km), looking ahead and a little down. A ping of radius 300 m
        // fired from the camera lights the ground on a circle of radius sqrt(0.3^2 - 0.002^2). Put real ground points
        // on that circle, project them with Co-Driver's projection, and rebuild them from the pixels alone.
        const int w = 1920, h = 1080;
        var cam = new CameraPose(new Vec3(0, 0, 0.002), PitchDeg: -10, RollDeg: 0, YawDeg: 0, FovDeg: 60);
        double r = 0.3;
        double ring = Math.Sqrt(r * r - 0.002 * 0.002);
        foreach (double bearing in new[] { -20.0, 0.0, 15.0 })
        {
            double a = bearing * Math.PI / 180;
            var truth = new Vec3(ring * Math.Sin(a), ring * Math.Cos(a), 0);
            ScreenPoint sp = ScreenProjection.Project(cam.PositionKm, truth, cam.PitchDeg, cam.RollDeg, cam.YawDeg, cam.FovDeg, w, h);
            Assert.True(sp.OnScreen);
            Vec3? p = PingGeometry.GroundPoint(sp.X - 0.5, sp.Y - 0.5, w, h, cam, cam.PositionKm, r);
            Assert.NotNull(p);
            Close(truth, p!.Value, 1e-9);
        }
    }

    [Fact]
    public void ToBody_lat_lon_radius()
    {
        BodyPoint b = PingGeometry.ToBody(new Vec3(0, 295, 0));
        Assert.Equal(0, b.LatDeg, 9);
        Assert.Equal(90, b.LonDeg, 9);
        Assert.Equal(295, b.RadiusKm, 9);
        Assert.Equal(90, PingGeometry.ToBody(new Vec3(0, 0, 10)).LatDeg, 9);
    }

    private static void Close(Vec3 expected, Vec3 actual, double tol)
    {
        Assert.InRange(actual.X, expected.X - tol, expected.X + tol);
        Assert.InRange(actual.Y, expected.Y - tol, expected.Y + tol);
        Assert.InRange(actual.Z, expected.Z - tol, expected.Z + tol);
    }
}
