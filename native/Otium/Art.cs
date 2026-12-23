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

    public static async Task<BitmapImage?> Load(string? url, int width, Func<bool>? wanted = null)
    {
        var path = await File_(url, wanted);
        return path is null || wanted?.Invoke() == false ? null : new BitmapImage { DecodePixelType = DecodePixelType.Logical, DecodePixelWidth = width, UriSource = new Uri(path) };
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
        return n > 20 && lum / n > 80;
    }
}
