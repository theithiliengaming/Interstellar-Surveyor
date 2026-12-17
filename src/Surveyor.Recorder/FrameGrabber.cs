using System.Diagnostics;
using Uplink.Capture;

namespace Surveyor.Recorder;

/// <summary>
/// Reads whole game frames through Co-Driver's Windows.Graphics.Capture session (see the linked WgcSession.cs),
/// cropped to the game's client area. For milestone 0 the frame is copied to the CPU and saved; the GPU pipeline
/// (milestone 2) will work on the captured texture instead.
/// </summary>
internal sealed class FrameGrabber : IDisposable
{
    private readonly GameWindow _window;
    private WgcSession? _session;
    private nint _hwnd;
    private byte[] _full = [];
    private long _lastPresented;

    public FrameGrabber(GameWindow window) => _window = window;

    public sealed record Grab(byte[] Bgra, int Width, int Height, double AgeSeconds);

    /// <summary>The newest frame, or null when there is no new one since the last call (or no game).</summary>
    public Grab? Next(out string? problem)
    {
        problem = null;
        GameWindowState state = _window.Resolve();
        if (!state.Found) { problem = "game window not found"; return null; }
        if (_session == null || _hwnd != state.Handle)
        {
            _session?.ReleaseUse();
            _session = WgcSession.Acquire(state.Handle);
            _hwnd = state.Handle;
        }

        if (!_session.Update()) { problem = "no frame yet"; return null; }
        long presented = _session.FramePresentedAt;
        if (presented == _lastPresented) return null;

        int fw = _session.ContentWidth, fh = _session.ContentHeight;
        var client = Native.ClientInCapture(state.Handle) ?? (0, 0, fw, fh);
        int x = Math.Clamp(client.X, 0, fw), y = Math.Clamp(client.Y, 0, fh);
        int w = Math.Min(client.Width, fw - x), h = Math.Min(client.Height, fh - y);
        if (w <= 0 || h <= 0) { problem = $"client area {client} is outside the {fw}x{fh} frame"; return null; }

        if (_full.Length != w * h * 4) _full = new byte[w * h * 4];
        if (!_session.TryRead(x, y, w, h, _full)) { problem = "frame read failed"; return null; }
        _lastPresented = presented;

        // SystemRelativeTime is QPC time in 100 ns units, the same clock as Stopwatch scaled to 100 ns.
        long now = (long)(Stopwatch.GetTimestamp() * (10_000_000.0 / Stopwatch.Frequency));
        double age = Math.Max(0, (now - presented) / 10_000_000.0);
        var copy = GC.AllocateUninitializedArray<byte>(_full.Length);
        _full.CopyTo(copy, 0);
        return new Grab(copy, w, h, age);
    }

    public void Dispose()
    {
        _session?.ReleaseUse();
        _session = null;
    }
}
