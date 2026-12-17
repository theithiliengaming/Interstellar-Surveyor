using System.Globalization;

namespace Surveyor.Recorder;

/// <summary>Key names for the command line, as Windows virtual-key codes.</summary>
internal static class Keys
{
    private static readonly Dictionary<string, int> Named = new(StringComparer.OrdinalIgnoreCase)
    {
        ["Tab"] = 0x09, ["Enter"] = 0x0D, ["Shift"] = 0x10, ["Ctrl"] = 0x11, ["Alt"] = 0x12, ["Space"] = 0x20,
        ["MouseLeft"] = 0x01, ["MouseRight"] = 0x02, ["MouseMiddle"] = 0x04, ["Mouse4"] = 0x05, ["Mouse5"] = 0x06,
        ["Insert"] = 0x2D, ["Delete"] = 0x2E, ["Home"] = 0x24, ["End"] = 0x23, ["PageUp"] = 0x21, ["PageDown"] = 0x22,
        ["Numpad0"] = 0x60, ["Numpad1"] = 0x61, ["Numpad2"] = 0x62, ["Numpad3"] = 0x63, ["Numpad4"] = 0x64,
        ["Numpad5"] = 0x65, ["Numpad6"] = 0x66, ["Numpad7"] = 0x67, ["Numpad8"] = 0x68, ["Numpad9"] = 0x69,
    };

    /// <summary>"Tab", "F9", "G", "Mouse4", or a hex code like "0x09".</summary>
    public static int Parse(string name)
    {
        if (Named.TryGetValue(name, out int vk)) return vk;
        if (name.Length == 1 && char.IsLetterOrDigit(name[0])) return char.ToUpperInvariant(name[0]);
        if (name.Length is 2 or 3 && (name[0] is 'F' or 'f') && int.TryParse(name[1..], out int n) && n is >= 1 and <= 24)
            return 0x70 + n - 1;
        if (name.StartsWith("0x", StringComparison.OrdinalIgnoreCase) &&
            int.TryParse(name[2..], NumberStyles.HexNumber, CultureInfo.InvariantCulture, out int hex))
            return hex;
        throw new ArgumentException($"Unknown key '{name}'. Use a name like Tab, F9, G, Mouse4, or a code like 0x09.");
    }
}

/// <summary>Turns a held key into one press (key went down since the last look).</summary>
internal sealed class KeyEdge(int vk)
{
    private bool _was;

    public bool Pressed()
    {
        bool down = Native.IsDown(vk);
        bool pressed = down && !_was;
        _was = down;
        return pressed;
    }
}
