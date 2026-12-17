using System.Runtime.InteropServices;

namespace Surveyor.Recorder;

internal static partial class Native
{
    [StructLayout(LayoutKind.Sequential)]
    public struct Rect { public int Left, Top, Right, Bottom; }

    [StructLayout(LayoutKind.Sequential)]
    public struct Point { public int X, Y; }

    [LibraryImport("user32.dll")]
    public static partial short GetAsyncKeyState(int vKey);

    [LibraryImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static partial bool GetClientRect(nint hwnd, out Rect rect);

    [LibraryImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static partial bool ClientToScreen(nint hwnd, ref Point point);

    [LibraryImport("dwmapi.dll")]
    public static partial int DwmGetWindowAttribute(nint hwnd, int attribute, out Rect value, int size);

    private const int DwmwaExtendedFrameBounds = 9;

    public static bool IsDown(int vKey) => (GetAsyncKeyState(vKey) & 0x8000) != 0;

    /// <summary>
    /// Where the game's drawing area (the client area) sits inside the frame Windows.Graphics.Capture hands over.
    /// WGC captures the visible window, borders and title bar included when the game is windowed; the camera
    /// model needs the client area only, because that is what the FOV covers.
    /// </summary>
    public static (int X, int Y, int Width, int Height)? ClientInCapture(nint hwnd)
    {
        if (!GetClientRect(hwnd, out Rect client)) return null;
        var origin = new Point();
        if (!ClientToScreen(hwnd, ref origin)) return null;
        if (DwmGetWindowAttribute(hwnd, DwmwaExtendedFrameBounds, out Rect frame, Marshal.SizeOf<Rect>()) != 0) return null;
        return (origin.X - frame.Left, origin.Y - frame.Top, client.Right - client.Left, client.Bottom - client.Top);
    }
}
