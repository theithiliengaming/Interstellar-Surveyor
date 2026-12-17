using Surveyor.Core;
using Uplink.Contracts;
using Xunit;

namespace Surveyor.Core.Tests;

public class StillTrackerTests
{
    [Fact]
    public void Unknown_until_a_window_of_readings()
    {
        var s = new StillTracker();
        s.Add(0, new Vec3(1, 2, 3), 10, 0);
        Assert.False(s.Now().Known);
    }

    [Fact]
    public void Hovering_with_tiny_drift_is_still()
    {
        var s = new StillTracker();
        for (int i = 0; i <= 30; i++) s.Add(i / 30.0, new Vec3(100, 200, 300 + i * 1e-6), 45, -20); // 0.03 m/s
        Assert.True(s.Now().Still);
    }

    [Fact]
    public void Moving_or_turning_is_not_still()
    {
        var moving = new StillTracker();
        for (int i = 0; i <= 30; i++) moving.Add(i / 30.0, new Vec3(100 + i * 0.0001, 200, 300), 45, -20); // 3 m/s
        Assert.False(moving.Now().Still);
        Assert.InRange(moving.Now().SpeedMs, 2.9, 3.1);

        var turning = new StillTracker();
        for (int i = 0; i <= 30; i++) turning.Add(i / 30.0, new Vec3(100, 200, 300), 359 + i * 0.1, -20); // 3 deg/s through 0
        Assert.False(turning.Now().Still);
        Assert.InRange(turning.Now().TurnDegPerS, 2.9, 3.1);
    }
}
