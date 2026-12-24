using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media;
using Microsoft.Win32;
using Windows.UI;

namespace Otium;

/// What you chose in Settings, put to work. The engine keeps it; a change shows at the click and is saved behind it.
public static class Prefs
{
    public static LookData Now { get; private set; } = new();
    public static readonly Color Dark = Color.FromArgb(255, 11, 11, 14);                    // behind pictures in both themes, and the ink on every accent
    public static bool Light { get; private set; } = Keep.Read("light");                    // known from the last time, so a light window never opens dark
    public static ElementTheme Theme => Light ? ElementTheme.Light : ElementTheme.Dark;
    /// What the plain screens stand on.
    public static Color Room => Light ? Color.FromArgb(255, 246, 246, 249) : Color.FromArgb(255, 14, 14, 18);
    /// Behind a picture and its words: nearly black, with a breath of its colour.
    public static Color Under(Color c) { static byte D(byte v, byte floor) => (byte)(floor + v * 0.085); return Plain ? Dark : Color.FromArgb(255, D(c.R, 6), D(c.G, 6), D(c.B, 8)); }
    /// The page below that picture.
    public static Color Ground(Color c) { static byte P(byte v) => (byte)(247 - (255 - v) * 0.085); return !Light ? Under(c) : Plain ? Room : Color.FromArgb(255, P(c.R), P(c.G), P(c.B)); }
    static double Lum(Color c) { static double L(byte v) { var x = v / 255.0; return x <= 0.03928 ? x / 12.92 : Math.Pow((x + 0.055) / 1.055, 2.4); } return 0.2126 * L(c.R) + 0.7152 * L(c.G) + 0.0722 * L(c.B); }
    /// A colour made for the dark, as deep as a light page needs it: 3 to 1 for a bar or a button, 4.6 to 1 for words.
    public static Color On(Color c, double need = 3.1)
    {
        if (!Light) return c; double top = Math.Max(c.R, Math.Max(c.G, c.B)), low = Math.Min(c.R, Math.Min(c.G, c.B)), full = top < 1 ? 0 : (top - low) / top; if (full > 0.15) full = Math.Min(1, full * 1.45);       // only made darker, a colour goes muddy: it gets more of itself too
        double Side(byte v) => top - low < 1 ? 1 : 1 - full * (top - v) / (top - low); var (r, g, b, room) = (Side(c.R), Side(c.G), Side(c.B), Lum(Room) + 0.05);
        for (var k = top; k > 24; k -= 3) { var d = Color.FromArgb(255, (byte)(r * k), (byte)(g * k), (byte)(b * k)); if (room / (Lum(d) + 0.05) >= need) return d; } return Dark;
    }
    /// The main button in the colour of a picture: that colour with dark letters on a dark page, a deep one with white letters on a light page.
    public static (Brush, Brush) Lead(Color c) => Light ? (new SolidColorBrush(On(c, 7.5)), new SolidColorBrush(Color.FromArgb(255, 255, 255, 255))) : (new SolidColorBrush(c), new SolidColorBrush(Dark));
    public static Color Accent { get; private set; } = Color.FromArgb(255, 255, 180, 84);
    public static SolidColorBrush Brush => (SolidColorBrush)Application.Current.Resources["Accent"];
    /// Your colour where the ground is dark in both themes: on a picture, in the games. In a style it is the theme's own "Lamp".
    public static SolidColorBrush Lamp { get; } = new(Color.FromArgb(255, 255, 180, 84));
    static SolidColorBrush? OfTheme(string theme) { foreach (var d in Application.Current.Resources.MergedDictionaries) if (d.ThemeDictionaries.TryGetValue(theme, out var t) && t is ResourceDictionary r && r.TryGetValue("Lamp", out var b)) return b as SolidColorBrush; return null; }
    /// How strong the small words beside the main ones are. Ink on a light page needs more than white on a dark one.
    public static double Soft => Light ? 0.8 : 0.66;
    /// The light page laid over the edges of a picture. Each fade goes from one strength to another along a curve, in small steps: a straight one shows where it begins and ends, as a band on a dark picture.
    public static LinearGradientBrush Melt(Color g, bool down, params (double From, double To, double A, double B)[] fades)
    {
        var b = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = down ? new(0, 1) : new(1, 0) };
        foreach (var (from, to, a, z) in fades) for (var i = 0; i <= 10; i++) { var t = i / 10.0; b.GradientStops.Add(new() { Offset = from + (to - from) * t, Color = Color.FromArgb((byte)Math.Round(255 * (a + (z - a) * t * t * (3 - 2 * t))), g.R, g.G, g.B) }); }
        return b;
    }
    public static bool Plain => Now.Page == "dark";     // pages keep one dark ground instead of the colour of their picture

    /// Light enough to stand on the dark ground and to carry dark letters: every one has a contrast of 8 or more to both.
    public static readonly (string Name, string Hex)[] Colours = [("Amber", "#FFB454"), ("Coral", "#FF9E80"), ("Rose", "#FF9DB5"), ("Orchid", "#E5A4F5"), ("Lavender", "#BDB2FF"), ("Sky", "#8CC8FF"), ("Lagoon", "#6FDCDC"), ("Mint", "#7EE0A8"), ("Lime", "#C5E36B"), ("Pearl", "#E6E3DB")];

    static readonly string[] Wearers = ["Accent", "TextControlBorderBrushFocused", "TextControlButtonForegroundPressed", "TextControlSelectionHighlightColor", "ToggleSwitchFillOn", "ToggleSwitchFillOnPointerOver", "ToggleSwitchFillOnPressed", "ToggleSwitchStrokeOn", "ToggleSwitchStrokeOnPointerOver", "ToggleSwitchStrokeOnPressed",
        "ProgressBarForeground", "ProgressRingForegroundThemeBrush", "SliderTrackValueFill", "SliderTrackValueFillPointerOver", "SliderTrackValueFillPressed", "SliderThumbBackground", "SliderThumbBackgroundPointerOver", "SliderThumbBackgroundPressed", "ComboBoxItemPillFillBrush"];
    static void Wear(Color c)
    {
        Lamp.Color = c; if (OfTheme("Default") is { } dark) dark.Color = c; Accent = c = On(c); if (OfTheme("Light") is { } light) light.Color = c; foreach (var k in Wearers) if (Application.Current.Resources[k] is SolidColorBrush b) b.Color = c; MainWindow.Now.Glows();
    }
    public static Color Read(string hex) => hex is ['#', ..] && hex.Length == 7 && int.TryParse(hex.AsSpan(1), System.Globalization.NumberStyles.HexNumber, null, out var v) ? Color.FromArgb(255, (byte)(v >> 16), (byte)(v >> 8), (byte)v) : Color.FromArgb(255, 255, 180, 84);

    static string pic = "";
    /// A file the app has put into your own folder: your picture or your banner.
    public static string? Own(string name) => name is "" or "auto" or "off" ? null : Path.Combine(MainWindow.Now.State.Home, "data", "me", name) is var p && File.Exists(p) ? p : null;
    public static async Task Take(AppState s)
    {
        Now = s.Look; pic = s.Pic; Size(); Shine(); await Paint();
        if (Keep.Read("spoilers")) { Keep.Write("spoilers", false); if (!Now.Spoilers) { Now.Spoilers = true; await Engine.Post("look", new Ask { Spoilers = true }); } }       // until 3.1 this was kept by the window itself
    }
    static readonly Windows.UI.ViewManagement.UISettings windows = new(); static bool listening;
    /// Dark, light, or as Windows has it at this moment. True: it is another one than before.
    static bool Shine()
    {
        var was = Light; Light = Now.Theme == "light" || Now.Theme == "windows" && windows.GetColorValue(Windows.UI.ViewManagement.UIColorType.Background) is { R: > 128 }; if (Light != was) Keep.Write("light", Light);
        if (!listening) { listening = true; windows.ColorValuesChanged += (_, _) => MainWindow.Now.DispatcherQueue.TryEnqueue(() => _ = Again()); }
        MainWindow.Now.Dress(); return Light != was;
    }
    static async Task Again() { if (Now.Theme == "windows" && Shine()) { await Paint(); MainWindow.Now.Anew(); } }
    static void Size() => Tile.Scale = Now.Covers switch { "small" => 0.84, "large" => 1.22, _ => 1 };
    public static async Task Paint() => Wear(Now.Accent == "picture" ? Own(pic) is { } own ? await Art.Tint(own) : Read("") : Read(Now.Accent));

    /// The eye on a page of episodes: the same choice as in Settings, without touching the screens behind.
    public static void Hide(bool on) { Now.Spoilers = on; _ = Engine.Post("look", new Ask { Spoilers = on }); }
    /// One choice. `Worn` means the screens behind this one were drawn with the old one and are made anew when you go back.
    public static void Set(Ask a)
    {
        var worn = a.Page is not null || a.Covers is not null || a.Rows is not null || a.Off is not null || a.Spoilers is not null || a.Accent is not null && Plain;
        Now.Theme = a.Theme ?? Now.Theme; Now.Accent = a.Accent ?? Now.Accent; Now.Page = a.Page ?? Now.Page; Now.Covers = a.Covers ?? Now.Covers; Now.Motion = a.Motion ?? Now.Motion; Now.Links = a.Links ?? Now.Links; Now.Start = a.Start ?? Now.Start;
        Now.Turn = a.Turn ?? Now.Turn; Now.Spoilers = a.Spoilers ?? Now.Spoilers; Now.Fun = a.Fun ?? Now.Fun; Now.Rows = a.Rows ?? Now.Rows; Now.Off = a.Off ?? Now.Off;
        if (a.Theme is not null) { if (Shine()) _ = Turn(); async Task Turn() { await Paint(); MainWindow.Now.Anew(); } }
        if (a.Accent is not null) _ = Paint(); if (a.Covers is not null) Size(); if (worn) MainWindow.Now.Worn(); _ = Send();
        async Task Send() { if (await Engine.Post("look", a) is not { Ok: true }) MainWindow.Now.Say("That could not be saved. Try again."); }
    }
}

/// Which app on this PC can open a page, and the link it understands. The forms are the ones Steam, Spotify and Epic publish.
public static class Apps
{
    static readonly (string Scheme, string Name)[] All = [("steam", "Steam"), ("spotify", "Spotify"), ("com.epicgames.launcher", "Epic Games")];
    public static bool Known(Uri u) => All.Any(a => a.Scheme == u.Scheme);
    /// Windows keeps a list of who opens which kind of link.
    public static bool Here(string scheme) { try { using var k = Registry.ClassesRoot.OpenSubKey(scheme); return k?.GetValue("URL Protocol") is not null; } catch (Exception e) when (e is System.Security.SecurityException or IOException or UnauthorizedAccessException) { return false; } }
    static string? Name(string scheme) => All.FirstOrDefault(a => a.Scheme == scheme).Name;

    public static (Uri Link, string Name)? For(Uri u)
    {
        if (Prefs.Now.Links != "app" || u.Scheme != "https" || Link(u) is not { } link) return null;
        var scheme = link[..link.IndexOf(':')]; return Here(scheme) && Uri.TryCreate(link, UriKind.Absolute, out var to) ? (to, Name(scheme)!) : null;
    }
    public static string? Link(Uri u)
    {
        var p = u.AbsolutePath.Split('/', StringSplitOptions.RemoveEmptyEntries).ToList(); if (p.Count > 0 && (p[0].StartsWith("intl-") || p[0].Length == 5 && p[0][2] == '-')) p.RemoveAt(0);       // the language in front
        static bool Id(string s) => s.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_' or '.');
        return (u.Host, p) switch
        {
            ("store.steampowered.com", ["app", var id, ..]) when id.All(char.IsAsciiDigit) => $"steam://store/{id}",
            ("open.spotify.com", [("track" or "album" or "artist" or "playlist") and var kind, var id, ..]) when Id(id) => $"spotify:{kind}:{id}",
            ("store.epicgames.com" or "www.epicgames.com", [.., ("p" or "product" or "bundles") and var kind, var slug]) when Id(slug) => $"com.epicgames.launcher://store/{kind}/{slug}",
            _ => null
        };
    }
    /// A song that came from another catalogue, looked up in Spotify.
    public static string? Song(string? words) => words is { Length: > 0 } && Prefs.Now.Links == "app" && Here("spotify") ? "spotify:search:" + Uri.EscapeDataString(words) : null;
}
