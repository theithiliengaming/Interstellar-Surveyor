using Uplink.Contracts;

namespace Surveyor.Core;

/// <summary>
/// Says whether the ship is holding still: how far it moved and how much the camera turned over the last
/// second or so. Pings only count for the per-pixel method when the camera held still through them, so the
/// recorder shows this live and logs it with every ping.
/// </summary>
public sealed class StillTracker
{
    private readonly object _gate = new();
    private readonly Queue<(double T, Vec3 PosKm, double Yaw, double Pitch)> _recent = new();

    public double WindowSeconds { get; init; } = 1.0;
    public double MaxSpeedMs { get; init; } = 0.5;
    public double MaxTurnDegPerS { get; init; } = 0.5;

    public void Add(double t, Vec3 posKm, double yawDeg, double pitchDeg)
    {
        lock (_gate)
        {
            _recent.Enqueue((t, posKm, yawDeg, pitchDeg));
            while (_recent.Count > 2 && _recent.Peek().T < t - WindowSeconds * 2) _recent.Dequeue();
        }
    }

    public readonly record struct State(bool Known, bool Still, double SpeedMs, double TurnDegPerS)
    {
        public override string ToString() => !Known ? "STILL?" : Still ? "STILL" : $"MOVING {SpeedMs:0.0} m/s {TurnDegPerS:0.0} deg/s";
    }

    /// <summary>Speed and turn rate between the newest reading and the oldest one within the window.</summary>
    public State Now()
    {
        lock (_gate)
        {
            if (_recent.Count < 2) return new State(false, false, double.NaN, double.NaN);
            var newest = _recent.Last();
            var oldest = _recent.FirstOrDefault(r => r.T >= newest.T - WindowSeconds);
            if (newest.T - oldest.T < WindowSeconds * 0.5) return new State(false, false, double.NaN, double.NaN);
            double dt = newest.T - oldest.T;
            double speed = PingGeometry.Length(PingGeometry.Sub(newest.PosKm, oldest.PosKm)) * 1000 / dt;
            double turn = Math.Max(AngleDiff(newest.Yaw, oldest.Yaw), AngleDiff(newest.Pitch, oldest.Pitch)) / dt;
            return new State(true, speed <= MaxSpeedMs && turn <= MaxTurnDegPerS, speed, turn);
        }
    }

    private static double AngleDiff(double a, double b) => Math.Abs(((a - b) % 360 + 540) % 360 - 180);
}
