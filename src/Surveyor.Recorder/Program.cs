using System.Globalization;
using System.Reflection;
using Surveyor.Core;
using Uplink.Capture;
using Uplink.Contracts;
using Uplink.Ocr;

namespace Surveyor.Recorder;

/// <summary>
/// Surveyor milestone 0 recorder. Records a test clip of the radar ping: whole game frames, the camera pose read
/// from r_DisplayInfo the way Co-Driver reads it, and the moments the ping key was pressed.
/// </summary>
internal static class Program
{
    private sealed record Options
    {
        public double Fps { get; init; } = 5;
        public double BurstFps { get; init; } = 30;
        public double BurstSeconds { get; init; } = 6;
        public int PoseHz { get; init; } = 30;
        public double Scale { get; init; } = 1.0;
        public int Quality { get; init; } = 92;
        public string PingKey { get; init; } = "Tab";
        public string MarkKey { get; init; } = "F8";
        public string StopKey { get; init; } = "F10";
        public double Seconds { get; init; }
        public string Out { get; init; } = "recordings";
        public string? Assets { get; init; }
        public string? Note { get; init; }
        public string Window { get; init; } = "Star Citizen";
        public string Process { get; init; } = "StarCitizen";
    }

    private static int Main(string[] args)
    {
        Options o;
        try { o = Parse(args); }
        catch (ArgumentException ex) { Console.Error.WriteLine(ex.Message); Console.Error.WriteLine(); Usage(); return 1; }
        if (o is null) { Usage(); return 0; }

        try { return Record(o); }
        catch (InvalidOperationException ex) { Console.Error.WriteLine(ex.Message); return 2; }
    }

    private static int Record(Options o)
    {
        int pingVk = Keys.Parse(o.PingKey), markVk = Keys.Parse(o.MarkKey), stopVk = Keys.Parse(o.StopKey);
        string assets = o.Assets ?? Path.Combine(AppContext.BaseDirectory, "Assets");

        var window = new GameWindow(o.Window, o.Process);
        if (!window.Resolve().Found)
            throw new InvalidOperationException($"Star Citizen was not found (a window titled \"{o.Window}\" or a process named \"{o.Process}\"). Start the game first.");

        var clock = new ClipClock();
        string folder = Path.GetFullPath(Path.Combine(o.Out, clock.StartedUtc.ToLocalTime().ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture)));
        Directory.CreateDirectory(Path.Combine(folder, "frames"));
        Console.WriteLine($"Surveyor recorder {Version()} (Co-Driver {CoDriverCommit()})");
        Console.WriteLine($"Clip: {folder}");

        // --- Pose: Co-Driver's own HUD finder, calibration and decoder ---------------------------------------
        Console.WriteLine("Finding the r_DisplayInfo text (keep the game showing it: r_DisplayInfo 3)...");
        var env = new GameSessionEnvironment(() => new HudLayout(), o.Window, o.Process, assets)
        {
            HudFoundOn = () => "",           // look for the HUD now rather than trusting a saved box
            Method = () => CaptureMethod.Wgc, // read the game even when another window is in front
        };
        PreparedSession prep = env.Prepare(new SessionRequest
        {
            RunsRoot = Path.Combine(folder, "co-driver-runs"),
            RateHz = o.PoseHz,
            Containers = LoadContainers(assets),
            Progress = step => Console.WriteLine($"  {step}"),
        });
        if (prep.HudNote is { } note) Console.WriteLine($"  {note}");

        using var poses = new ClipCsv(Path.Combine(folder, "poses.csv"), ClipFiles.PosesHeader);
        using var frames = new ClipCsv(Path.Combine(folder, "frames.csv"), ClipFiles.FramesHeader);
        using var pings = new ClipCsv(Path.Combine(folder, "pings.csv"), ClipFiles.PingsHeader);
        using var notes = new ClipCsv(Path.Combine(folder, "notes.csv"), ClipFiles.NotesHeader);
        var writer = new JpegWriter(o.Quality, o.Scale, workers: 3, queue: 24); // room for a 30 fps burst
        using var stop = new CancellationTokenSource();
        Console.CancelKeyPress += (_, e) => { e.Cancel = true; stop.Cancel(); };

        int gameW = 0, gameH = 0;
        long poseMisses = 0;
        PositionSample? lastPose = null;
        var still = new StillTracker();
        long burstUntil = 0;   // Stopwatch timestamp; frames are taken at the burst rate until then
        string? frameProblem = null;
        ClipManifest Manifest(bool final) => new()
        {
            StartedUtc = clock.StartedUtc,
            SurveyorVersion = Version(),
            CoDriverCommit = CoDriverCommit(),
            GameWidth = gameW,
            GameHeight = gameH,
            FrameScale = o.Scale,
            FrameRateHz = o.Fps,
            BurstRateHz = o.BurstFps,
            BurstSeconds = o.BurstSeconds,
            PoseRateHz = o.PoseHz,
            JpegQuality = o.Quality,
            PingKey = o.PingKey,
            HudNote = prep.HudNote,
            Note = o.Note,
            DurationSeconds = final ? clock.Now : null,
            FramesWritten = final ? writer.Written : null,
            FramesDropped = final ? writer.Dropped : null,
            PosesWritten = final ? poses.Rows : null,
            PingsWritten = final ? pings.Rows : null,
        };

        // --- Pose thread ------------------------------------------------------------------------------------
        var poseThread = new Thread(() =>
        {
            var period = TimeSpan.FromSeconds(1.0 / o.PoseHz);
            using IRoiCapture capture = prep.Capture;
            while (!stop.IsCancellationRequested)
            {
                DateTime began = DateTime.UtcNow;
                CaptureResult res = capture.Capture(out ReadOnlySpan<byte> bgra);
                if (res.Ok)
                {
                    DateTime stamp = res.StampOf(clock.UtcNow);
                    PositionSample s = prep.Decoder.Decode(bgra, res.Stride, stamp, out FrameStageTimings _);
                    if (s.HasPosition || s.Pitch.HasValue)
                    {
                        double t = clock.SecondsAt(stamp);
                        poses.Row(ClipFiles.PoseRow(t, s));
                        lastPose = s;
                        if ((s.Local ?? s.Global) is { } pos && s.Yaw is { } yaw)
                            still.Add(t, pos, yaw, s.Pitch ?? 0);
                    }
                    else Interlocked.Increment(ref poseMisses);
                }
                Sleep(began, period);
            }
        }) { IsBackground = true, Name = "pose", Priority = ThreadPriority.BelowNormal };

        // --- Frame thread -----------------------------------------------------------------------------------
        bool manifestWritten = false;
        var frameThread = new Thread(() =>
        {
            using var grabber = new FrameGrabber(window);
            long index = 0;
            while (!stop.IsCancellationRequested)
            {
                DateTime began = DateTime.UtcNow;
                bool burst = System.Diagnostics.Stopwatch.GetTimestamp() < Interlocked.Read(ref burstUntil);
                var period = TimeSpan.FromSeconds(1.0 / (burst ? o.BurstFps : o.Fps));
                FrameGrabber.Grab? g = null;
                try { g = grabber.Next(out frameProblem); }
                catch (InvalidOperationException ex) { frameProblem = ex.Message; }
                if (g != null)
                {
                    double t = clock.Now - g.AgeSeconds;
                    if (!manifestWritten)
                    {
                        gameW = g.Width; gameH = g.Height;
                        Manifest(final: false).Save(folder);
                        manifestWritten = true;
                    }
                    string file = $"{index:D6}.jpg";
                    var job = new JpegWriter.Job(index, Path.Combine(folder, "frames", file), g.Bgra, g.Width, g.Height);
                    if (writer.TryAdd(job))
                    {
                        int sw = Math.Max(1, (int)Math.Round(g.Width * Math.Min(1, o.Scale)));
                        int sh = Math.Max(1, (int)Math.Round(g.Height * Math.Min(1, o.Scale)));
                        frames.Row(index, t, "frames/" + file, sw, sh);
                        index++;
                    }
                }
                Sleep(began, period);
            }
        }) { IsBackground = true, Name = "frames", Priority = ThreadPriority.BelowNormal };

        poseThread.Start();
        frameThread.Start();

        Console.WriteLine();
        Console.WriteLine($"Recording. Ping key: {o.PingKey}   mark a moment: {o.MarkKey}   stop: {o.StopKey} or Ctrl+C");
        var ping = new KeyEdge(pingVk);
        var mark = new KeyEdge(markVk);
        var stopKey = new KeyEdge(stopVk);
        DateTime nextStatus = DateTime.UtcNow;
        while (!stop.IsCancellationRequested)
        {
            if (ping.Pressed())
            {
                // Fast frames from now: the per-pixel timing needs the frames while the ping crosses the ground.
                Interlocked.Exchange(ref burstUntil, System.Diagnostics.Stopwatch.GetTimestamp() +
                    (long)(o.BurstSeconds * System.Diagnostics.Stopwatch.Frequency));
                StillTracker.State st = still.Now();
                pings.Row(clock.Now, o.PingKey, st.Known ? (object)(st.Still ? 1 : 0) : null, st.SpeedMs, st.TurnDegPerS);
                Console.WriteLine($"  PING at {clock.Now:0.000} s  {st}" + (st.Known && !st.Still ? "  <- hold still for the per-pixel method" : ""));
            }
            if (mark.Pressed()) { notes.Row(clock.Now, "mark"); Console.WriteLine($"  mark at {clock.Now:0.000} s"); }
            if (stopKey.Pressed()) stop.Cancel();
            if (o.Seconds > 0 && clock.Now >= o.Seconds) stop.Cancel();
            if (DateTime.UtcNow >= nextStatus)
            {
                nextStatus = DateTime.UtcNow.AddSeconds(2);
                PositionSample? p = lastPose;
                string where = p?.Local is { } l ? $"local {l.X:0.000} {l.Y:0.000} {l.Z:0.000} km ({p.ContainerName})"
                    : p?.Global is { } gl ? $"global {gl.X:0.0} {gl.Y:0.0} {gl.Z:0.0} km" : "no position";
                Console.WriteLine($"  {clock.Now,7:0.0} s  {still.Now()}  frames {writer.Written} (dropped {writer.Dropped})  poses {poses.Rows} (misses {Interlocked.Read(ref poseMisses)})  pings {pings.Rows}  {where}  fov {p?.Fov:0.#}" +
                                  (frameProblem != null ? $"  [{frameProblem}]" : ""));
            }
            Thread.Sleep(4); // ~250 checks a second, so a quick tap of the ping key is not missed
        }

        Console.WriteLine("Stopping...");
        poseThread.Join(2000);
        frameThread.Join(2000);
        writer.DisposeAsync().AsTask().GetAwaiter().GetResult();
        Manifest(final: true).Save(folder);
        Console.WriteLine($"Saved {writer.Written} frames ({writer.Dropped} dropped), {poses.Rows} poses, {pings.Rows} pings in {clock.Now:0.0} s.");
        Console.WriteLine(folder);
        return 0;
    }

    private static void Sleep(DateTime began, TimeSpan period)
    {
        TimeSpan left = period - (DateTime.UtcNow - began);
        if (left > TimeSpan.Zero) Thread.Sleep(left);
    }

    private static ContainerIndex LoadContainers(string assets)
    {
        string path = Path.Combine(assets, "sc_containers.csv");
        if (!File.Exists(path)) return ContainerIndex.Empty;
        ContainerCatalog catalog = ContainerCatalog.LoadObjectContainers(path, out _);
        return new ContainerIndex(catalog.Entries);
    }

    private static string Version() =>
        typeof(Program).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion ?? "dev";

    private static string CoDriverCommit() =>
        typeof(Program).Assembly.GetCustomAttributes<AssemblyMetadataAttribute>().FirstOrDefault(a => a.Key == "CoDriverCommit")?.Value ?? "dev";

    private static Options? Parse(string[] args)
    {
        var o = new Options();
        for (int i = 0; i < args.Length; i++)
        {
            string a = args[i];
            string Value() => i + 1 < args.Length ? args[++i] : throw new ArgumentException($"{a} needs a value");
            double Num() => double.Parse(Value(), CultureInfo.InvariantCulture);
            o = a switch
            {
                "-h" or "--help" or "/?" => null!,
                "--fps" => o with { Fps = Num() },
                "--burst-fps" => o with { BurstFps = Num() },
                "--burst-seconds" => o with { BurstSeconds = Num() },
                "--pose-hz" => o with { PoseHz = (int)Num() },
                "--scale" => o with { Scale = Num() },
                "--quality" => o with { Quality = (int)Num() },
                "--ping-key" => o with { PingKey = Value() },
                "--mark-key" => o with { MarkKey = Value() },
                "--stop-key" => o with { StopKey = Value() },
                "--seconds" => o with { Seconds = Num() },
                "--out" => o with { Out = Value() },
                "--assets" => o with { Assets = Value() },
                "--note" => o with { Note = Value() },
                "--window" => o with { Window = Value() },
                "--process" => o with { Process = Value() },
                _ => throw new ArgumentException($"Unknown option {a}"),
            };
            if (o is null) return null;
        }
        if (o.Fps is <= 0 or > 60) throw new ArgumentException("--fps must be between 0 and 60");
        if (o.BurstFps is <= 0 or > 120) throw new ArgumentException("--burst-fps must be between 0 and 120");
        if (o.BurstSeconds is < 0 or > 30) throw new ArgumentException("--burst-seconds must be between 0 and 30");
        if (o.PoseHz is < 1 or > 60) throw new ArgumentException("--pose-hz must be between 1 and 60");
        if (o.Scale is <= 0 or > 1) throw new ArgumentException("--scale must be above 0 and at most 1");
        if (o.Quality is < 1 or > 100) throw new ArgumentException("--quality must be 1-100");
        return o;
    }

    private static void Usage() => Console.WriteLine("""
        Surveyor recorder (milestone 0): records a radar-ping test clip.

        Start Star Citizen with r_DisplayInfo 3 showing (first person), then run:
          Surveyor.Recorder.exe [options]

        Options:
          --fps N          frames saved per second between pings (default 5)
          --burst-fps N    frames per second after each ping (default 30)
          --burst-seconds N  how long the burst lasts (default 6)
          --pose-hz N      r_DisplayInfo reads per second (default 30)
          --scale S        save frames at this size, 0-1 (default 1 = full size)
          --quality Q      JPEG quality 1-100 (default 92)
          --ping-key K     the key you ping with (default Tab)
          --mark-key K     marks a moment in notes.csv (default F8)
          --stop-key K     stops recording (default F10; Ctrl+C works too)
          --seconds N      stop after N seconds
          --note TEXT      saved in clip.json (e.g. "flat ice, New Babbage, Mustang")
          --out DIR        where clips go (default .\recordings)

        At each heading: hold still, ping, wait for the ring to pass, then turn. The status line
        shows STILL or MOVING; pings fired while moving are logged but skipped by the per-pixel method.

        Keys: names like Tab, F9, G, Mouse4, Numpad5, or codes like 0x09.
        """);
}
