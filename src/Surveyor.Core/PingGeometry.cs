using Uplink.Contracts;

namespace Surveyor.Core;

/// <summary>
/// Turns a lit pulse pixel into a ground point.
///
/// The camera model is the inverse of Co-Driver's <c>Uplink.Navigation.ScreenProjection</c>, which already places
/// overlay markers correctly in the game: camera axes are X right, Y forward, Z up; the FOV from r_DisplayInfo is
/// vertical by default; positions are in km in the zone's local frame (the moon or planet's own frame, centred on
/// the body).
///
/// A pixel gives a ray from the camera. The ping is a sphere around where it was fired, growing at a known speed,
/// so at any moment its radius is known. Where the ray meets the sphere is the ground point that is lit.
/// </summary>
public static class PingGeometry
{
    public enum FovAxis { Vertical, Horizontal, Diagonal }

    /// <summary>Focal length in pixels; the same formula as ScreenProjection.FocalLength.</summary>
    public static double FocalLength(double fovDegrees, int width, int height, FovAxis axis = FovAxis.Vertical)
    {
        double span = axis switch
        {
            FovAxis.Horizontal => width,
            FovAxis.Diagonal => Math.Sqrt((double)width * width + (double)height * height),
            _ => height,
        };
        return span / 2.0 / Math.Tan(fovDegrees * Math.PI / 360.0);
    }

    /// <summary>
    /// World direction to camera axes. Must match ScreenProjection.ToCameraAxes exactly (the tests check this
    /// against Co-Driver's code), because both read the same r_DisplayInfo angles.
    /// </summary>
    public static Vec3 ToCameraAxes(Vec3 world, double pitchDeg, double rollDeg, double yawDeg)
    {
        double c = -pitchDeg * Math.PI / 180.0;
        double b = -rollDeg * Math.PI / 180.0;
        double a = -yawDeg * Math.PI / 180.0;
        double x = world.X, y = world.Y, z = world.Z;

        double x1 = x * Math.Cos(a) - y * Math.Sin(a);
        double y1 = x * Math.Sin(a) + y * Math.Cos(a);
        double z1 = z;

        double x2 = x1 * Math.Cos(b) + z1 * Math.Sin(b);
        double z2 = -x1 * Math.Sin(b) + z1 * Math.Cos(b);
        double y2 = y1;

        double y3 = y2 * Math.Cos(c) - z2 * Math.Sin(c);
        double z3 = y2 * Math.Sin(c) + z2 * Math.Cos(c);
        return new Vec3(x2, y3, z3);
    }

    /// <summary>Camera axes back to a world direction: the three rotations of ToCameraAxes undone in reverse order.</summary>
    public static Vec3 FromCameraAxes(Vec3 cam, double pitchDeg, double rollDeg, double yawDeg)
    {
        double c = -pitchDeg * Math.PI / 180.0;
        double b = -rollDeg * Math.PI / 180.0;
        double a = -yawDeg * Math.PI / 180.0;
        double x3 = cam.X, y3 = cam.Y, z3 = cam.Z;

        double y2 = y3 * Math.Cos(c) + z3 * Math.Sin(c);
        double z2 = -y3 * Math.Sin(c) + z3 * Math.Cos(c);
        double x2 = x3;

        double x1 = x2 * Math.Cos(b) - z2 * Math.Sin(b);
        double z1 = x2 * Math.Sin(b) + z2 * Math.Cos(b);
        double y1 = y2;

        double x = x1 * Math.Cos(a) + y1 * Math.Sin(a);
        double y = -x1 * Math.Sin(a) + y1 * Math.Cos(a);
        return new Vec3(x, y, z1);
    }

    /// <summary>Unit world direction of the ray through pixel (px, py), measured to the pixel's centre.</summary>
    public static Vec3 PixelRay(double px, double py, int width, int height, CameraPose pose, FovAxis axis = FovAxis.Vertical)
    {
        double f = FocalLength(pose.FovDeg, width, height, axis);
        var cam = new Vec3((px + 0.5 - width / 2.0) / f, 1.0, -(py + 0.5 - height / 2.0) / f);
        return Normalise(FromCameraAxes(cam, pose.PitchDeg, pose.RollDeg, pose.YawDeg));
    }

    /// <summary>
    /// Where a ray from <paramref name="origin"/> along unit <paramref name="dir"/> meets a sphere. Returns the
    /// distance along the ray, or null if it misses or the hit is behind the camera. The camera is normally inside
    /// the ping (it starts at the ship), so the far root is the one that is seen.
    /// </summary>
    public static double? RaySphere(Vec3 origin, Vec3 dir, Vec3 centre, double radius)
    {
        Vec3 oc = Sub(origin, centre);
        double b = Dot(dir, oc);
        double c = Dot(oc, oc) - radius * radius;
        double disc = b * b - c;
        if (disc < 0) return null;
        double s = Math.Sqrt(disc);
        double far = -b + s;
        double near = -b - s;
        if (near > 0) return near;   // camera outside the sphere: first surface it reaches
        if (far > 0) return far;     // camera inside: where the ray leaves the sphere
        return null;
    }

    /// <summary>The lit ground point for one pulse pixel, or null if the ray cannot reach the ping's shell.</summary>
    public static Vec3? GroundPoint(double px, double py, int width, int height, CameraPose camera, Vec3 pingOrigin,
        double pingRadiusKm, FovAxis axis = FovAxis.Vertical)
    {
        Vec3 dir = PixelRay(px, py, width, height, camera, axis);
        double? t = RaySphere(camera.PositionKm, dir, pingOrigin, pingRadiusKm);
        return t is { } d ? Add(camera.PositionKm, Scale(dir, d)) : null;
    }

    /// <summary>Latitude, longitude (degrees) and distance from the body's centre (km) of a local-frame point.</summary>
    public static BodyPoint ToBody(Vec3 localKm)
    {
        double r = Length(localKm);
        double lat = r > 0 ? Math.Asin(Math.Clamp(localKm.Z / r, -1, 1)) * 180.0 / Math.PI : 0;
        double lon = Math.Atan2(localKm.Y, localKm.X) * 180.0 / Math.PI;
        return new BodyPoint(lat, lon, r);
    }

    public static Vec3 Add(Vec3 a, Vec3 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
    public static Vec3 Sub(Vec3 a, Vec3 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
    public static Vec3 Scale(Vec3 a, double k) => new(a.X * k, a.Y * k, a.Z * k);
    public static double Dot(Vec3 a, Vec3 b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;
    public static double Length(Vec3 a) => Math.Sqrt(Dot(a, a));
    public static Vec3 Normalise(Vec3 a) => Scale(a, 1.0 / Length(a));
}

/// <summary>Camera position (km, zone-local frame) and r_DisplayInfo angles.</summary>
public readonly record struct CameraPose(Vec3 PositionKm, double PitchDeg, double RollDeg, double YawDeg, double FovDeg);

public readonly record struct BodyPoint(double LatDeg, double LonDeg, double RadiusKm);
