using System.Diagnostics;
using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Uplink.Contracts;

namespace Surveyor.Core;

/// <summary>
/// One recording ("clip"): a folder with a manifest, the frames as JPEG, and three CSV files that share one clock.
/// The Python tools in tools/analysis read the same layout (see docs/CLIP-FORMAT.md).
///
/// <code>
/// recordings/20261217-153000/
///   clip.json      what was recorded and how
///   frames/        000000.jpg, 000001.jpg, ...
///   frames.csv     index, t, file, width, height
///   poses.csv      t, global xyz, local xyz, container, pitch, yaw, roll, fov, flags
///   pings.csv      t, key, still, speed_m_s, turn_deg_s
///   notes.csv      t, text (what the person marked while recording)
/// </code>
///
/// <c>t</c> is seconds since the clip started, from one monotonic clock (Stopwatch), so frames, poses and pings line
/// up without trusting the wall clock. The manifest keeps the UTC start for reference.
/// </summary>
public sealed record ClipManifest
{
    public const int CurrentFormat = 1;

    public int Format { get; init; } = CurrentFormat;
    public required DateTime StartedUtc { get; init; }
    public required string SurveyorVersion { get; init; }
    public required string CoDriverCommit { get; init; }
    public required int GameWidth { get; init; }
    public required int GameHeight { get; init; }
    public required double FrameScale { get; init; }
    public required double FrameRateHz { get; init; }
    public double? BurstRateHz { get; init; }
    public double? BurstSeconds { get; init; }
    public required double PoseRateHz { get; init; }
    public required int JpegQuality { get; init; }
    public required string PingKey { get; init; }
    public string FovAxis { get; init; } = "vertical";
    public string? HudNote { get; init; }
    public string? Note { get; init; }

    /// <summary>Filled in when the clip ends.</summary>
    public double? DurationSeconds { get; init; }
    public long? FramesWritten { get; init; }
    public long? FramesDropped { get; init; }
    public long? PosesWritten { get; init; }
    public long? PingsWritten { get; init; }

    public static readonly JsonSerializerOptions Json = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    public void Save(string folder) =>
        File.WriteAllText(Path.Combine(folder, "clip.json"), JsonSerializer.Serialize(this, Json));

    public static ClipManifest Load(string folder) =>
        JsonSerializer.Deserialize<ClipManifest>(File.ReadAllText(Path.Combine(folder, "clip.json")), Json)
        ?? throw new InvalidDataException("clip.json is empty");
}

/// <summary>Seconds since the clip started, on the Stopwatch clock.</summary>
public sealed class ClipClock
{
    private readonly long _start = Stopwatch.GetTimestamp();

    public DateTime StartedUtc { get; } = DateTime.UtcNow;

    public double Now => SecondsAt(Stopwatch.GetTimestamp());

    public double SecondsAt(long stopwatchTimestamp) => (stopwatchTimestamp - _start) / (double)Stopwatch.Frequency;

    /// <summary>Clip time of a UTC stamp taken from this clock's own UtcAt (used to carry Co-Driver's frame stamps).</summary>
    public double SecondsAt(DateTime utc) => (utc - StartedUtc).TotalSeconds;

    public DateTime UtcAt(double seconds) => StartedUtc + TimeSpan.FromSeconds(seconds);

    public DateTime UtcNow => UtcAt(Now);
}

/// <summary>Writes one CSV file of a clip, one line at a time, safe to call from several threads.</summary>
public sealed class ClipCsv : IDisposable
{
    private readonly StreamWriter _writer;
    private readonly object _gate = new();
    public long Rows { get; private set; }

    public ClipCsv(string path, string header)
    {
        _writer = new StreamWriter(path, append: false, new UTF8Encoding(false)) { AutoFlush = false, NewLine = "\n" };
        _writer.WriteLine(header);
    }

    public void Row(params object?[] cells)
    {
        var line = string.Join(",", cells.Select(Cell));
        lock (_gate)
        {
            _writer.WriteLine(line);
            Rows++;
            if (Rows % 64 == 0) _writer.Flush();
        }
    }

    private static string Cell(object? value) => value switch
    {
        null => "",
        double d => double.IsFinite(d) ? d.ToString("R", CultureInfo.InvariantCulture) : "",
        float f => f.ToString("R", CultureInfo.InvariantCulture),
        IFormattable x => x.ToString(null, CultureInfo.InvariantCulture),
        string s when s.IndexOfAny([',', '"', '\n', '\r']) >= 0 => "\"" + s.Replace("\"", "\"\"") + "\"",
        _ => value.ToString() ?? "",
    };

    public void Dispose()
    {
        lock (_gate)
        {
            _writer.Flush();
            _writer.Dispose();
        }
    }
}

/// <summary>The CSV layouts. Python reads these by header name, so columns can be added but not renamed.</summary>
public static class ClipFiles
{
    public const string FramesHeader = "index,t,file,width,height";
    public const string PosesHeader = "t,gx,gy,gz,lx,ly,lz,container,pitch,yaw,roll,fov,flags";
    public const string PingsHeader = "t,key,still,speed_m_s,turn_deg_s";
    public const string NotesHeader = "t,text";

    public static object?[] PoseRow(double t, PositionSample s) =>
    [
        t,
        s.Global?.X, s.Global?.Y, s.Global?.Z,
        s.Local?.X, s.Local?.Y, s.Local?.Z,
        s.ContainerName,
        s.Pitch, s.Yaw, s.Roll, s.Fov,
        (int)s.Flags,
    ];
}
