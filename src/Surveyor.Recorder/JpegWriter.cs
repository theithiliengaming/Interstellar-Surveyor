using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading.Channels;

namespace Surveyor.Recorder;

/// <summary>
/// Saves frames as JPEG on background threads. If the disk or encoder falls behind, new frames are dropped
/// (and counted) rather than slowing the capture or the game.
/// </summary>
internal sealed class JpegWriter : IAsyncDisposable
{
    public sealed record Job(long Index, string Path, byte[] Bgra, int Width, int Height);

    private readonly Channel<Job> _queue;
    private readonly Task[] _workers;
    private readonly double _scale;
    private readonly ImageCodecInfo _codec;
    private readonly EncoderParameters _params;
    private long _written, _dropped;

    public long Written => Interlocked.Read(ref _written);
    public long Dropped => Interlocked.Read(ref _dropped);

    public JpegWriter(int quality, double scale, int workers = 2, int queue = 6)
    {
        _scale = scale;
        _codec = ImageCodecInfo.GetImageEncoders().First(c => c.FormatID == ImageFormat.Jpeg.Guid);
        _params = new EncoderParameters(1) { Param = { [0] = new EncoderParameter(Encoder.Quality, (long)quality) } };
        _queue = Channel.CreateBounded<Job>(new BoundedChannelOptions(queue)
        {
            FullMode = BoundedChannelFullMode.Wait, SingleWriter = true,
        });
        _workers = Enumerable.Range(0, workers).Select(_ => Task.Run(Work)).ToArray();
    }

    /// <summary>Queues a frame; returns false (and counts a drop) if the queue is full.</summary>
    public bool TryAdd(Job job)
    {
        if (_queue.Writer.TryWrite(job)) return true;
        Interlocked.Increment(ref _dropped);
        return false;
    }

    private async Task Work()
    {
        await foreach (Job job in _queue.Reader.ReadAllAsync())
        {
            Save(job);
            Interlocked.Increment(ref _written);
        }
    }

    private void Save(Job job)
    {
        GCHandle pin = GCHandle.Alloc(job.Bgra, GCHandleType.Pinned);
        try
        {
            // Alpha from the capture is not meaningful, so read the pixels as 32-bit RGB.
            using var src = new Bitmap(job.Width, job.Height, job.Width * 4, PixelFormat.Format32bppRgb, pin.AddrOfPinnedObject());
            if (_scale >= 0.999)
            {
                src.Save(job.Path, _codec, _params);
                return;
            }
            int w = Math.Max(1, (int)Math.Round(job.Width * _scale)), h = Math.Max(1, (int)Math.Round(job.Height * _scale));
            using var small = new Bitmap(w, h, PixelFormat.Format24bppRgb);
            using (var g = Graphics.FromImage(small))
            {
                g.InterpolationMode = InterpolationMode.HighQualityBilinear;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                g.DrawImage(src, 0, 0, w, h);
            }
            small.Save(job.Path, _codec, _params);
        }
        finally
        {
            pin.Free();
        }
    }

    public async ValueTask DisposeAsync()
    {
        _queue.Writer.TryComplete();
        await Task.WhenAll(_workers);
        _params.Dispose();
    }
}
