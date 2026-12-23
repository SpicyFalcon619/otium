using System.Runtime.InteropServices.WindowsRuntime;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.Graphics.Imaging;
using Windows.System;
using Windows.UI;

namespace Otium;

/// What a picture is cut to, how large it is kept at most, and where it goes. `Put` answers with what went wrong, or nothing.
public sealed record Frame(string Title, string Yes, double Wide, int Most, bool Round, Func<byte[], Task<string?>> Put)
{
    public static async Task<string> Store(byte[] all, string folder, string what)
    {
        var name = $"{what}-{DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}.jpg"; await File.WriteAllBytesAsync(Path.Combine(Keep.Folder(Path.Combine("data", folder)), name), all); return name;
    }
    static async Task<string?> You(Ask a) => await Engine.Post("profile", a) is { Ok: true } ? null : "the engine did not answer";
    public static Frame Of(bool round) => round
        ? new("Your picture", "Use this picture", 1, 640, true, async all => await You(new Ask { Pic = await Store(all, "me", "face") }))
        : new("Your banner", "Use this banner", 3.4, 1920, false, async all => await You(new Ask { Banner = await Store(all, "me", "banner") }));
}

/// Choosing the part of a picture that is used. The picture moves under a window that stays where it is.
public sealed partial class Crop : UserControl, IOver
{
    const double Most = 6;                              // how far it zooms in
    readonly SoftwareBitmap whole; readonly Frame form; readonly Action? then; readonly double W, H; double zoom = 1, cx, cy; bool busy, quiet;
    readonly Canvas stage = new() { Background = new SolidColorBrush(Color.FromArgb(0, 255, 255, 255)) }; readonly Image pic; readonly CompositeTransform at = new(); readonly Grid ground = new() { Background = new SolidColorBrush(Color.FromArgb(255, 6, 6, 8)) };
    readonly Microsoft.UI.Xaml.Shapes.Path shade = new() { Fill = new SolidColorBrush(Color.FromArgb(0xC4, 6, 6, 8)), IsHitTestVisible = false }, edge = new() { Stroke = new SolidColorBrush(Color.FromArgb(0xE0, 255, 255, 255)), StrokeThickness = 1.5, IsHitTestVisible = false };
    readonly Slider slide = new() { Minimum = 0, Maximum = 100, Width = 220, VerticalAlignment = VerticalAlignment.Center, IsThumbToolTipEnabled = false }; readonly Button use;
    Windows.Foundation.Rect hole;

    /// Reads the picture first; what cannot be read never opens an empty window.
    public static Task Open(string? path, bool round, Action? then = null) => Open(path, Frame.Of(round), async () =>
    {
        await MainWindow.Now.Refresh(); then?.Invoke(); MainWindow.Now.Changed(); MainWindow.Now.Say(round ? "This is your picture now" : "This is your banner now");
    });
    public static async Task Open(string? path, Frame form, Action? then = null)
    {
        SoftwareBitmap? got = null;
        if (path is not null) try
        {
            using var f = File.OpenRead(path); var d = await BitmapDecoder.CreateAsync(f.AsRandomAccessStream()); var k = Math.Min(1, 2600.0 / Math.Max(d.PixelWidth, d.PixelHeight));
            got = await d.GetSoftwareBitmapAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Premultiplied, new BitmapTransform { ScaledWidth = (uint)Math.Max(1, d.PixelWidth * k), ScaledHeight = (uint)Math.Max(1, d.PixelHeight * k), InterpolationMode = BitmapInterpolationMode.Fant }, ExifOrientationMode.RespectExifOrientation, ColorManagementMode.ColorManageToSRgb);
        }
        catch (Exception) { }                           // not a picture, or one Windows has no reader for
        if (got is null) { MainWindow.Now.Say("That picture could not be read. Try another one."); return; }
        if (Math.Min(got.PixelWidth, got.PixelHeight) < 80) { got.Dispose(); MainWindow.Now.Say("That picture is too small. It should be at least 80 pixels each way."); return; }
        var source = new SoftwareBitmapSource(); await source.SetBitmapAsync(got); MainWindow.Now.Over(new Crop(got, source, form, then));
    }
    Crop(SoftwareBitmap whole, SoftwareBitmapSource source, Frame form, Action? then)
    {
        (this.whole, this.form, this.then) = (whole, form, then); (W, H) = (whole.PixelWidth, whole.PixelHeight); (cx, cy) = (W / 2, form.Round && H > W * 1.2 ? H * 0.36 : H / 2);        // a face on a poster is in its upper half
        pic = new() { Source = source, Width = W, Height = H, Stretch = Stretch.Fill, RenderTransform = at, IsHitTestVisible = false }; stage.Children.Add(pic); stage.Children.Add(shade); stage.Children.Add(edge);
        ground.RowDefinitions.Add(new() { Height = new(1, GridUnitType.Star) }); ground.RowDefinitions.Add(new() { Height = GridLength.Auto }); ground.Children.Add(stage);
        ground.Children.Add(new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, Margin = new(0, 54, 0, 0), IsHitTestVisible = false, Children = { new TextBlock { Text = form.Title, FontFamily = Look.Poster, FontSize = 36, HorizontalAlignment = HorizontalAlignment.Center }, new TextBlock { Text = "Drag to move it, turn the wheel to come closer", FontSize = 14, Opacity = 0.74, HorizontalAlignment = HorizontalAlignment.Center } } });
        use = Look.Button(form.Yes, "Lead", () => _ = Keep_()); var no = Look.Button("Cancel", "Act", MainWindow.Now.Shut);
        FontIcon Sign(string g) => new() { Glyph = g, FontSize = 15, Opacity = 0.8 }; Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(slide, "How close");
        var foot = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14, HorizontalAlignment = HorizontalAlignment.Center, Margin = new(0, 14, 0, 30), Children = { Sign("\uE71F"), slide, Sign("\uE8A3"), new Border { Width = 18 }, no, use } }; Grid.SetRow(foot, 1); ground.Children.Add(foot); ground.Children.Add(Theatre.Close()); Content = ground;
        stage.SizeChanged += (_, _) => Fit(); slide.ValueChanged += (_, e) => { if (!quiet) Zoom(Math.Pow(Most, e.NewValue / 100)); };
        Windows.Foundation.Point? last = null;
        stage.PointerPressed += (s, e) => { if (stage.CapturePointer(e.Pointer)) last = e.GetCurrentPoint(stage).Position; };
        stage.PointerMoved += (_, e) => { if (last is not { } p) return; var q = e.GetCurrentPoint(stage).Position; Move(p.X - q.X, p.Y - q.Y); last = q; };
        stage.PointerReleased += (_, e) => { last = null; stage.ReleasePointerCapture(e.Pointer); }; stage.PointerCaptureLost += (_, _) => last = null;
        stage.PointerWheelChanged += (_, e) => { var p = e.GetCurrentPoint(stage); Zoom(zoom * Math.Pow(1.0012, p.Properties.MouseWheelDelta), p.Position); e.Handled = true; };
    }
    double Near => Math.Max(hole.Width / W, hole.Height / H) * zoom;
    void Fit()
    {
        double w = stage.ActualWidth, h = stage.ActualHeight; if (w < 10 || h < 10) return; double room = h - 134, top = 122;
        var vh = Math.Min(room, Math.Min(form.Wide > 1.1 ? 520 : form.Round ? 460 : 560, Math.Min(w - 80, 1120) / form.Wide)); var vw = vh * form.Wide; hole = new((w - vw) / 2, top + Math.Max(0, (room - vh) / 2), Math.Max(40, vw), Math.Max(40, vh));
        Geometry Form() => form.Round ? new EllipseGeometry { Center = new(hole.X + hole.Width / 2, hole.Y + hole.Height / 2), RadiusX = hole.Width / 2, RadiusY = hole.Height / 2 } : new RectangleGeometry { Rect = hole };
        shade.Data = new GeometryGroup { FillRule = FillRule.EvenOdd, Children = { new RectangleGeometry { Rect = new(0, 0, w, h) }, Form() } }; edge.Data = Form(); stage.Clip = new RectangleGeometry { Rect = new(0, 0, w, h) }; Draw();
    }
    void Move(double x, double y) { cx += x / Near; cy += y / Near; Draw(); }
    void Zoom(double to, Windows.Foundation.Point? around = null)
    {
        to = Math.Clamp(to, 1, Most); double mx = hole.X + hole.Width / 2, my = hole.Y + hole.Height / 2; var p = around ?? new(mx, my); double px = cx + (p.X - mx) / Near, py = cy + (p.Y - my) / Near;
        zoom = to; cx = px - (p.X - mx) / Near; cy = py - (p.Y - my) / Near; quiet = true; slide.Value = Math.Log(zoom) / Math.Log(Most) * 100; quiet = false; Draw();
    }
    void Draw()                                         // the window is always filled: the picture stops at its own edge
    {
        var s = Near; double hw = hole.Width / 2 / s, hh = hole.Height / 2 / s; cx = Math.Clamp(cx, hw, Math.Max(hw, W - hw)); cy = Math.Clamp(cy, hh, Math.Max(hh, H - hh));
        at.ScaleX = at.ScaleY = s; at.TranslateX = hole.X + hole.Width / 2 - cx * s; at.TranslateY = hole.Y + hole.Height / 2 - cy * s;
    }
    async Task Keep_()
    {
        if (busy) return; busy = true; use.IsEnabled = false; var s = Near; double w = hole.Width / s, h = hole.Height / s; var out_ = Math.Min(1, form.Most / w);       // never larger than what is there
        try
        {
            using var mem = new Windows.Storage.Streams.InMemoryRandomAccessStream(); var enc = await BitmapEncoder.CreateAsync(BitmapEncoder.JpegEncoderId, mem); enc.SetSoftwareBitmap(whole);
            uint fw = (uint)Math.Round(W * out_), fh = (uint)Math.Round(H * out_), bw = Math.Min(fw, (uint)Math.Round(w * out_)), bh = Math.Min(fh, (uint)Math.Round(h * out_));
            enc.BitmapTransform.ScaledWidth = fw; enc.BitmapTransform.ScaledHeight = fh; enc.BitmapTransform.InterpolationMode = BitmapInterpolationMode.Fant;
            enc.BitmapTransform.Bounds = new BitmapBounds { X = Math.Min(fw - bw, (uint)Math.Round((cx - w / 2) * out_)), Y = Math.Min(fh - bh, (uint)Math.Round((cy - h / 2) * out_)), Width = bw, Height = bh }; await enc.FlushAsync();
            var bytes = new byte[mem.Size]; mem.Seek(0); await mem.ReadAsync(bytes.AsBuffer(), (uint)mem.Size, Windows.Storage.Streams.InputStreamOptions.None);
            if (await form.Put(bytes) is { } wrong) throw new IOException(wrong);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Runtime.InteropServices.COMException or ArgumentException) { busy = false; use.IsEnabled = true; MainWindow.Now.Say("It could not be saved: " + e.Message); return; }
        MainWindow.Now.Shut(); then?.Invoke();
    }
    public bool Key(VirtualKey k)
    {
        switch (k)
        {
            case VirtualKey.Escape: MainWindow.Now.Shut(); return true;
            case VirtualKey.Enter: _ = Keep_(); return true;
            case VirtualKey.Left: Move(-14, 0); return true;
            case VirtualKey.Right: Move(14, 0); return true;
            case VirtualKey.Up: Move(0, -14); return true;
            case VirtualKey.Down: Move(0, 14); return true;
            case VirtualKey.Add or (VirtualKey)187: Zoom(zoom * 1.12); return true;
            case VirtualKey.Subtract or (VirtualKey)189: Zoom(zoom / 1.12); return true;
            default: return false;
        }
    }
    public void Land() => use.Focus(FocusState.Programmatic);
    public void Closing() { pic.Source = null; whole.Dispose(); }
}

/// Where a profile picture or a banner comes from.
public static class Portrait
{
    public static void FromPc(bool round, Action? then = null) => FromPc(path => Crop.Open(path, round, then));
    public static async void FromPc(Func<string, Task> go)
    {
        var pick = new Microsoft.Windows.Storage.Pickers.FileOpenPicker(MainWindow.Now.AppWindow.Id) { SuggestedStartLocation = Microsoft.Windows.Storage.Pickers.PickerLocationId.PicturesLibrary, CommitButtonText = "Choose" };
        foreach (var x in new[] { ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".avif" }) pick.FileTypeFilter.Add(x);
        if (await pick.PickSingleFileAsync() is { } f) await go(f.Path);
    }
    /// A picture of a title, in the best size there is.
    public static async Task FromTile(Tile t, bool round, Action? then = null)
    {
        MainWindow.Now.Say("Getting the full picture"); string? path = null; foreach (var u in round ? new[] { t.Url, t.Full, t.Poster, t.Wide } : [t.Full, t.Url, t.Poster, t.Wide]) if (u is not null && (path = await Art.File_(u, first: true)) is not null) break;
        MainWindow.Now.Hush(); await Crop.Open(path, round, then);
    }
    public static async Task Drop(bool round) { await Engine.Post("profile", round ? new Ask { Pic = "" } : new Ask { Banner = "auto" }); await MainWindow.Now.Refresh(); MainWindow.Now.Changed(); }
    public static MenuFlyout Menu(bool round)
    {
        var m = new MenuFlyout(); var s = MainWindow.Now.State; void One(string text, string glyph, Action go) { var i = new MenuFlyoutItem { Text = text, Icon = new FontIcon { Glyph = glyph } }; i.Click += (_, _) => go(); m.Items.Add(i); }
        One("From this PC", "\uE8B7", () => FromPc(round)); One("From my library", "\uE8F1", () => MainWindow.Now.Pictures(round));
        if (round) { if (s.Pic != "") One("Take it off", "\uE74D", () => _ = Drop(true)); }
        else { if (s.Banner != "auto") One("One of my favourites, changing daily", "\uE72C", () => _ = Drop(false)); if (s.Banner != "off") One("No banner", "\uE74D", async () => { await Engine.Post("profile", new Ask { Banner = "off" }); await MainWindow.Now.Refresh(); MainWindow.Now.Changed(); }); }
        return m;
    }
}

/// A picture from what you watch, play and read: first the title, then one of its pictures.
public sealed partial class PickView : UserControl, IScreen
{
    readonly bool round; readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly TextBlock title = new() { FontFamily = Look.Poster, FontSize = 54, TextTrimming = TextTrimming.CharacterEllipsis }, message = new() { FontSize = 16, Opacity = 0.78, Margin = new(58, 6, 56, 40), TextWrapping = TextWrapping.Wrap };
    readonly TextBox box = new() { Style = Look.Of("Field"), PlaceholderText = "Search for a title or a person", Width = 420 }; readonly Button again;
    readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5, Layout = new Shelving() }; readonly DispatcherTimer typing = new() { Interval = TimeSpan.FromMilliseconds(380) };
    readonly Waiting wait = Waiting.Rows("tall", "tall"); List<Row> all = [], titles = []; int turn; bool asleep; double wasAt;
    public Color Ground => Prefs.Room;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public PickView(bool round)
    {
        this.round = round; again = Look.Button("Another title", "Act", Titles); Look.Show(again, false);
        var tools = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Margin = new(56, 14, 56, 28), Children = { again, box } }; title.Margin = new(56, 62, 56, 0);
        scroll.Content = new StackPanel { Children = { title, tools, rows, message, wait, new Border { Height = 30 } } }; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } };
        scroll.ViewChanged += (_, _) => Moved?.Invoke(); rows.ElementPrepared += Look.RowReady; box.TextChanged += (_, _) => { typing.Stop(); typing.Start(); }; typing.Tick += (_, _) => { typing.Stop(); _ = Find(); };
        Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(box, "Title or person to search"); _ = Find();
    }
    void Put(List<Row> to) { all = to; if (!asleep) rows.ItemsSource = to; scroll.ChangeView(null, 0, null, true); }
    void Titles() { turn++; wait.Done(); title.Text = round ? "Choose a picture" : "Choose a banner"; Look.Show(again, false); Look.Show(box, true); message.Text = titles.Count > 0 ? "" : "Nothing in your library yet. Search for a title."; Put(titles); }
    async Task Find()
    {
        Titles(); var me = turn; var text = box.Text.Trim(); if (titles.Count == 0) { message.Text = ""; wait.Form("tall", "tall"); wait.Show(); }
        List<Row> got; var lost = false;
        if (text.Length < 2) got = (await Engine.Get("profile", Wire.Default.ProfileData))?.Rows ?? [];
        else
        {
            var d = await Engine.Get($"find?q={Uri.EscapeDataString(text)}&wait=2", Wire.Default.SearchData); lost = d is not { Error: null }; got = d?.Rows ?? [];
            if (d?.Best is { } best && !got.Any(r => r.Tiles.Any(t => t.Key == best.Key && t.Id == best.Id))) got.Insert(0, new Row { Title = "Most likely", Tiles = [best] });
        }
        if (me != turn) return; wait.Done(); got = [.. got.Where(r => r.Tiles.Any(t => t.Id is not null || t.Key is not null) && r.Shape != "chip")];
        foreach (var r in got) { r.More = null; r.Tiles = [.. r.Tiles.Where(t => t.Id is not null || t.Key is not null)]; r.Ready(t => _ = Pictures(t)); }
        titles = got; message.Text = got.Count > 0 ? "" : lost ? "The search did not work just now. Try again." : text.Length < 2 ? "Nothing in your library yet. Search for a title." : $"Nothing found for \u201C{text}\u201D. Check the spelling, or try fewer words."; Put(got);
    }
    async Task Pictures(Tile of)
    {
        var me = ++turn; title.Text = of.Title; Look.Show(again, true); Look.Show(box, false); message.Text = ""; wait.Form(round ? "round" : "shot", round ? "tall" : "shot"); wait.Show(); Put([]);
        var ask = of.Id is { } id ? "id=" + Uri.EscapeDataString(id) : "key=" + Uri.EscapeDataString(of.Key!); TitleData? d = null;
        for (var n = 0; n < 8; n++) { d = await Engine.Get($"page?full=1&{ask}", Wire.Default.TitleData); if (me != turn) return; if (d is not { Loading: true } and not { Wait: true }) break; await Task.Delay(700); }
        var rows = new List<Row>(); void Line(string name, string shape, IEnumerable<Tile> tiles)
        {
            var good = tiles.Where(t => (t.Poster ?? t.Wide) is not null).DistinctBy(t => t.Poster ?? t.Wide).Take(40).Select(t => new Tile { Title = t.Title, Sub = t.Sub, Poster = t.Poster, Wide = t.Wide, Url = shape is "round" ? t.Poster?.Replace("/t/p/w185/", "/t/p/h632/") : t.Url, Full = t.Full, Kind = "picture" }).ToList();
            if (good.Count > 0) rows.Add(new Row { Title = name, Shape = shape, Tiles = good }.Ready(t => _ = Portrait.FromTile(t, round, () => MainWindow.Now.Done(this))));
        }
        if (d is { Error: null })
        {
            var cover = new Tile { Title = of.Title, Poster = d.Poster, Full = d.Poster }; var scene = new Tile { Title = of.Title, Poster = d.Back ?? d.Wide, Full = d.Back ?? d.Wide };
            var stills = d.Shots.Prepend(scene); if (!round) Line("Scenes", "shot", stills);
            if (round) { Line("Faces", "round", d.Cast.Concat(d.Makers)); Line("Covers", d.Kind is "music" or "person" or "album" ? "square" : "tall", d.Posters.Prepend(cover)); Line("Scenes", "shot", stills); } else Line("Covers", d.Kind is "music" or "person" or "album" ? "square" : "tall", d.Posters.Prepend(cover));
        }
        wait.Done(); message.Text = rows.Count > 0 ? "" : "There are no pictures of this one. Try another title."; Put(rows);
    }
    public Task Fresh() => Task.CompletedTask;
    public void Land() => box.Focus(FocusState.Programmatic);
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; rows.ItemsSource = null; }
    public void Wake() { if (!asleep) return; asleep = false; rows.ItemsSource = all; UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); }
}
