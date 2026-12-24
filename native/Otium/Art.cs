using System.Security.Cryptography;
using System.Text;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.Graphics.Imaging;
using Windows.UI;

namespace Otium;

/// Pictures: read from the cache on disk, decoded at the size they are shown, never kept once off screen.
public static partial class Art
{
    public static string Folder = "";
    static readonly SemaphoreSlim Gate = new(10), Slow = new(4);        // Wikipedia hands out one picture at a time; the others need not wait for that

    const string Own = "otium:"; static string? shelf;        // a picture from this PC that a title wears: it lies beside the library, not in the cache
    static string At(string url) => url.StartsWith(Own) ? Path.Combine(shelf ??= Keep.Folder(Path.Combine("data", "covers")), Path.GetFileName(url[Own.Length..])) : Path.Combine(Folder, Convert.ToHexStringLower(SHA1.HashData(Encoding.UTF8.GetBytes(url))) + ".img");
    public static bool Here(string? url) => string.IsNullOrEmpty(url) || File.Exists(At(url));

    [System.Text.RegularExpressions.GeneratedRegex(@"/t/p/\w+/|/\d+x\d+(?:bb)?(?=[-./])|/(?:extraLarge|large|medium|small|original_untouched|medium_portrait)/|-[SML](?=\.jpg)|\.(?:256|512)(?=\.jpg)|0000(?:b273|1e02)|\?.*", System.Text.RegularExpressions.RegexOptions.IgnoreCase)]
    private static partial System.Text.RegularExpressions.Regex Size();
    /// The same picture, whatever its size.
    public static bool Same(string? a, string? b) => a == b || a is not null && b is not null && Size().Replace(a, "/") == Size().Replace(b, "/");

    /// Where the picture is on disk, fetched first if needed. `wanted` is asked again when its turn comes, so covers of a screen you left are skipped.
    public static async Task<string?> File_(string? url, Func<bool>? wanted = null, bool first = false)
    {
        if (string.IsNullOrEmpty(url) || Folder == "") return null;
        var path = At(url);
        if (File.Exists(path)) return path;
        if (first) return await Engine.Fetch(url) && File.Exists(path) ? path : null;          // the big picture never waits in line
        var gate = url.Contains("wikimedia.org") ? Slow : Gate; await gate.WaitAsync();
        try { return File.Exists(path) || wanted?.Invoke() != false && await Engine.Fetch(url) && File.Exists(path) ? path : null; }
        finally { gate.Release(); }
    }

    public static async Task<BitmapImage?> Load(string? url, int width, Func<bool>? wanted = null, double tall = 0)
    {
        var path = await File_(url, wanted);
        return path is null || wanted?.Invoke() == false ? null : Fill(path, width, tall);
    }
    /// A picture big enough to fill a frame of this size both ways. A banner is five times as wide as it is tall: decoded at the width of a tile it had 80 lines
    /// left, which were then stretched over all of it. So whatever is wider than its frame is measured by its height. Without a height only the width counts.
    public static BitmapImage Fill(string path, double wide, double tall = 0)
    {
        if (tall > 0 && Measure(path) is (> 0, > 0) and var (w, h)) wide = Math.Max(wide, Math.Min(Math.Ceiling(tall * w / h), w));
        return new() { DecodePixelType = DecodePixelType.Logical, DecodePixelWidth = (int)wide, UriSource = new Uri(path) };
    }
    /// Width and height as the first bytes of the file say them, without decoding it. (0, 0): a kind of file this does not know.
    public static (int W, int H) Measure(string path)
    {
        try
        {
            using var f = File.OpenRead(path); Span<byte> b = stackalloc byte[30]; if (f.ReadAtLeast(b, 30, false) < 30) return default;
            static int Big(ReadOnlySpan<byte> x) => x[0] << 8 | x[1]; static int Small_(ReadOnlySpan<byte> x) => x[0] | x[1] << 8;
            if (b[0] == 0x89 && b[1] == 'P') return (Big(b[16..]) << 16 | Big(b[18..]), Big(b[20..]) << 16 | Big(b[22..]));
            if (b[0] == 'G' && b[1] == 'I') return (Small_(b[6..]), Small_(b[8..]));
            if (b[0] == 'R' && b[8] == 'W') return b[15] switch
            {
                (byte)'X' => (1 + (b[24] | b[25] << 8 | b[26] << 16), 1 + (b[27] | b[28] << 8 | b[29] << 16)),
                (byte)'L' => (1 + (Small_(b[21..]) & 0x3FFF), 1 + ((b[22] >> 6 | b[23] << 2 | b[24] << 10) & 0x3FFF)),
                _ => (Small_(b[26..]) & 0x3FFF, Small_(b[28..]) & 0x3FFF)
            };
            if (b[0] != 0xFF || b[1] != 0xD8) return default;
            for (long at = 2; ;)                                // a JPEG is a row of parts, each with its length; the one that starts with C0 to CF (but not C4, C8, CC) has the size
            {
                f.Position = at; if (f.ReadAtLeast(b[..9], 9, false) < 9 || b[0] != 0xFF) return default; if (b[1] == 0xFF) { at++; continue; }
                if (b[1] is >= 0xC0 and <= 0xCF and not (0xC4 or 0xC8 or 0xCC)) return (Big(b[7..]), Big(b[5..])); at += 2 + Big(b[2..]);
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return default; }
    }

    static async Task<byte[]?> Small(string path, uint w, uint h)
    {
        try
        {
            using var f = File.OpenRead(path);
            var d = await BitmapDecoder.CreateAsync(f.AsRandomAccessStream());
            var p = await d.GetPixelDataAsync(BitmapPixelFormat.Rgba8, BitmapAlphaMode.Straight, new BitmapTransform { ScaledWidth = w, ScaledHeight = h, InterpolationMode = BitmapInterpolationMode.Fant },
                ExifOrientationMode.IgnoreExifOrientation, ColorManagementMode.DoNotColorManage);
            return p.DetachPixelData();
        }
        catch { return null; }
    }

    /// The colour a picture is remembered by: its most vivid area, made light enough to read.
    public static async Task<Color> Tint(string? path)
    {
        var fallback = Color.FromArgb(255, 205, 205, 214);
        if (path is null || await Small(path, 16, 16) is not { } px) return fallback;
        double r = 0, g = 0, b = 0, sum = 0;
        for (var i = 0; i + 3 < px.Length; i += 4)
        {
            double max = Math.Max(px[i], Math.Max(px[i + 1], px[i + 2])), min = Math.Min(px[i], Math.Min(px[i + 1], px[i + 2]));
            var w = max < 40 ? 0 : Math.Pow((max - min) / max, 2) * max;
            r += px[i] * w; g += px[i + 1] * w; b += px[i + 2] * w; sum += w;
        }
        if (sum < 200) return fallback;
        r /= sum; g /= sum; b /= sum;
        var top = Math.Max(r, Math.Max(g, b)); var k = 238 / Math.Max(1, top);
        r *= k; g *= k; b *= k;
        var lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;                 // deep blues and reds need lifting to stay readable
        var lift = lum < 150 ? (150 - lum) / (255 - lum) : 0;
        byte L(double v) => (byte)Math.Clamp(v + (255 - v) * lift, 0, 255);
        return Color.FromArgb(255, L(r), L(g), L(b));
    }

    /// Some title logos are drawn in black for white posters; those would vanish here.
    public static async Task<bool> Readable(string path)
    {
        if (await Small(path, 64, 32) is not { } px) return false;
        double lum = 0, n = 0;
        for (var i = 0; i + 3 < px.Length; i += 4) if (px[i + 3] > 90) { lum += 0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]; n++; }
        return n > 20 && (Prefs.Light ? lum / n < 120 : lum / n > 80);        // most logos are made in white: on a light page the name is written instead
    }
}
