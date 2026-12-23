using System.Runtime.InteropServices;
using Microsoft.UI.Input;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Microsoft.Web.WebView2.Core;
using Windows.System;
using Windows.UI;

namespace Otium;

/// Something that lies over the whole window until it is closed. It hears the keys first.
public interface IOver { bool Key(VirtualKey k); void Closing(); void Land(); }

/// Pictures in full size, one after the other.
public sealed partial class Viewer : UserControl, IOver
{
    readonly List<Tile> all; readonly string name; readonly Tile? of; int at, turn; bool closed;
    readonly Image picture = new() { Stretch = Stretch.Uniform, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly ScrollViewer zoom = new() { ZoomMode = ZoomMode.Enabled, MinZoomFactor = 1, MaxZoomFactor = 5, HorizontalScrollMode = ScrollMode.Enabled, VerticalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollBarVisibility = ScrollBarVisibility.Hidden, IsTabStop = false, HorizontalContentAlignment = HorizontalAlignment.Center, VerticalContentAlignment = VerticalAlignment.Center };
    readonly TextBlock count = new() { FontSize = 14, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center };
    readonly ItemsRepeater strip = new() { ItemTemplate = Look.TileT, HorizontalCacheLength = 0.5, Layout = new StackLayout { Orientation = Orientation.Horizontal, Spacing = 10 } };
    readonly ScrollViewer film = new() { HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false, Height = 62, HorizontalAlignment = HorizontalAlignment.Center };
    readonly Button before, after; readonly List<Tile> thumbs; bool drag; Windows.Foundation.Point from; double h0, v0;

    /// `of` is the title they belong to, when it is one that can wear them.
    public static void Open(List<Tile> all, Tile first, string name, Tile? of = null)
    {
        Motion.Take("pic", Look.Picture(first.Holder)); MainWindow.Now.Over(new Viewer(all, all.IndexOf(first), name, of));
    }
    Viewer(List<Tile> all, int at, string name, Tile? of)
    {
        (this.all, this.at, this.name, this.of) = (all, Math.Max(0, at), name, of);
        var g = new Grid { Background = new SolidColorBrush(Color.FromArgb(255, 6, 6, 8)) }; g.RowDefinitions.Add(new() { Height = new(1, GridUnitType.Star) }); g.RowDefinitions.Add(new() { Height = GridLength.Auto });
        var room = new Grid { Children = { picture } }; zoom.Content = room; zoom.Margin = new(76, 56, 76, 16); g.Children.Add(zoom);
        zoom.SizeChanged += (_, e) => { room.Width = e.NewSize.Width; room.Height = e.NewSize.Height; };
        zoom.DoubleTapped += (_, e) => { var p = e.GetPosition(zoom); if (zoom.ZoomFactor > 1.05) zoom.ChangeView(0, 0, 1); else zoom.ChangeView(p.X * 1.5, p.Y * 1.5, 2.5f); };
        // A mouse drags a picture that is larger than the window.
        zoom.AddHandler(PointerPressedEvent, new PointerEventHandler((_, e) => { if (zoom.ZoomFactor <= 1.01) return; drag = true; from = e.GetCurrentPoint(this).Position; (h0, v0) = (zoom.HorizontalOffset, zoom.VerticalOffset); }), true);
        zoom.AddHandler(PointerMovedEvent, new PointerEventHandler((_, e) => { if (!drag) return; var q = e.GetCurrentPoint(this); if (!q.Properties.IsLeftButtonPressed) { drag = false; return; } zoom.ChangeView(h0 + from.X - q.Position.X, v0 + from.Y - q.Position.Y, null, true); }), true);
        zoom.AddHandler(PointerReleasedEvent, new PointerEventHandler((_, _) => drag = false), true);
        zoom.PointerWheelChanged += (_, e) => { if (!e.KeyModifiers.HasFlag(VirtualKeyModifiers.Control) && zoom.ZoomFactor <= 1.01) { Go(e.GetCurrentPoint(null).Properties.MouseWheelDelta < 0 ? 1 : -1); e.Handled = true; } };
        g.Tapped += (_, e) => { if (ReferenceEquals(e.OriginalSource, g)) MainWindow.Now.Shut(); };
        before = Arrow("\uE76B", "Previous picture", HorizontalAlignment.Left, -1); after = Arrow("\uE76C", "Next picture", HorizontalAlignment.Right, 1); g.Children.Add(before); g.Children.Add(after);
        g.Children.Add(Theatre.Close());
        thumbs = [.. all.Select((t, i) => new Tile { Shape = "thumb", Wide = t.Poster ?? t.Wide, Title = $"Picture {i + 1}", Shown = true, Do = _ => { var by = i - this.at; if (by != 0) Go(by); } })];
        strip.ItemsSource = thumbs; strip.ElementPrepared += Look.Ready; strip.ElementClearing += Look.Gone; film.Content = strip;
        var foot = new Grid { Margin = new(28, 0, 28, 20), ColumnSpacing = 24 }; foot.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); foot.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); foot.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); Grid.SetRow(foot, 1);
        var acts = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, VerticalAlignment = VerticalAlignment.Center, Children = { Look.Button("Save", "Small", () => _ = Store(false)), As() } };
        Grid.SetColumn(film, 1); Grid.SetColumn(acts, 2); foot.Children.Add(count); foot.Children.Add(film); foot.Children.Add(acts); g.Children.Add(foot);
        Look.Show(film, all.Count > 1); Content = g;
        Loaded += async (_, _) => { await Draw(0); };
        Button As()
        {
            var b = Look.Button("Use it as", "Small", () => { }); var m = new MenuFlyout(); void One(string text, Action go) { var i = new MenuFlyoutItem { Text = text }; i.Click += (_, _) => go(); m.Items.Add(i); }
            if (of is not null) { One("The cover of this title", () => _ = Wardrobe.From(of, this.all[this.at], false)); if (of.Kind != "music") One("The big picture of this title", () => _ = Wardrobe.From(of, this.all[this.at], true)); m.Items.Add(new MenuFlyoutSeparator()); }
            One("My profile picture", () => _ = Portrait.FromTile(this.all[this.at], true)); One("My banner", () => _ = Portrait.FromTile(this.all[this.at], false)); One("Wallpaper", () => _ = Store(true)); b.Click += (_, _) => m.ShowAt(b); return b;
        }
        Button Arrow(string glyph, string label, HorizontalAlignment side, int by)
        {
            var b = new Button { Style = Look.Of("Icon"), Width = 48, Height = 48, CornerRadius = new(24), FontSize = 18, Content = glyph, HorizontalAlignment = side, VerticalAlignment = VerticalAlignment.Center, Margin = new(16) }; b.Click += (_, _) => Go(by); Look.Press(b);
            Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(b, label); return b;
        }
    }
    void Go(int by) { var to = at + by; if (to < 0 || to >= all.Count) return; at = to; _ = Draw(Math.Sign(by)); }
    async Task Draw(int way)
    {
        var me = ++turn; var t = all[at]; count.Text = $"{at + 1} of {all.Count}"; before.IsEnabled = at > 0; after.IsEnabled = at < all.Count - 1; zoom.ChangeView(0, 0, 1, true);
        for (var i = 0; i < thumbs.Count; i++) thumbs[i].Chosen = i == at;
        film.ChangeView(Math.Max(0, at * 106 - film.ActualWidth / 2 + 48), null, null, !Look.Motion);
        var sharp = Art.File_(t.Url ?? t.Poster, first: true);
        if (!sharp.IsCompleted && await Art.File_(t.Poster, first: true) is { } small && me == turn && !closed) await Put(small, me);       // the small one is there at once
        var shown = picture.Source is not null && !sharp.IsCompleted;
        if (!shown && way != 0) Motion.Enter(picture, way * 70, 0, 0, 300);
        if (await sharp is { } path && me == turn && !closed) await Put(path, me);
        if (way == 0) Motion.Give("pic", picture);
        foreach (var n in new[] { at + 1, at - 1 }) if (n >= 0 && n < all.Count && me == turn) await Art.File_(all[n].Url, () => me == turn);       // its neighbours go to disk
    }
    async Task Put(string path, int me)
    {
        var done = new TaskCompletionSource(); var img = new BitmapImage { UriSource = new Uri(path), DecodePixelType = DecodePixelType.Physical, DecodePixelWidth = 1920 };
        img.ImageOpened += (_, _) => done.TrySetResult(); img.ImageFailed += (_, _) => done.TrySetResult(); if (me == turn) picture.Source = img; await Task.WhenAny(done.Task, Task.Delay(1200)); picture.UpdateLayout();
    }
    async Task Store(bool wall)
    {
        var t = all[at]; MainWindow.Now.Say("Getting the full picture");
        var src = await Art.File_(t.Full ?? t.Url ?? t.Poster, first: true) ?? await Art.File_(t.Url ?? t.Poster, first: true);
        if (src is null) { MainWindow.Now.Say("The picture did not arrive. Try again."); return; }
            try
            {
                var b = new byte[12]; using (var f = File.OpenRead(src)) f.ReadExactly(b); var ext = b[0] == 0x89 ? ".png" : b[0] == (byte)'R' && b[8] == (byte)'W' ? ".webp" : ".jpg";
                var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyPictures), "Otium"); Directory.CreateDirectory(dir);
                var clean = string.Concat(name.Select(c => Path.GetInvalidFileNameChars().Contains(c) ? ' ' : c)).Trim(); var to = Path.Combine(dir, $"{clean} {at + 1}{ext}"); File.Copy(src, to, true);
                if (!wall) { MainWindow.Now.Say("Saved in your Pictures, in the folder Otium", () => { Look.Folder(to, true); return Task.CompletedTask; }, "Show it"); return; }
                MainWindow.Now.Say(SystemParametersInfoW(20, 0, to, 3) != 0 ? "This is your wallpaper now" : "Windows did not take this picture as a wallpaper");
            }
            catch (IOException e) { MainWindow.Now.Say("It could not be saved: " + e.Message); }
    }
    [LibraryImport("user32.dll", StringMarshalling = StringMarshalling.Utf16)] private static partial int SystemParametersInfoW(uint what, uint a, string path, uint how);

    public bool Key(VirtualKey k)
    {
        if (k is VirtualKey.Left or VirtualKey.Up) Go(-1); else if (k is VirtualKey.Right or VirtualKey.Down) Go(1); else if (k == VirtualKey.Home) Go(-at); else if (k == VirtualKey.End) Go(all.Count - 1 - at);
        else if (k == VirtualKey.Escape) MainWindow.Now.Shut(); else return false;
        return true;
    }
    public void Land() => after.Focus(FocusState.Programmatic);
    public void Closing()
    {
        closed = true; turn++; if (Look.Picture(all[at].Holder) is { } back) { Motion.Take("picback", picture); Motion.Give("picback", back); }        // it goes back to its place in the row
        picture.Source = null; strip.ItemsSource = null;
    }
}

/// Trailers and clips, inside the app. YouTube through Windows' own web view, Steam's directly. Nothing of it stays in memory once it is closed.
public sealed partial class Theatre : UserControl, IOver
{
    readonly List<Tile> all; int at; WebView2? web; MediaPlayerElement? film; bool closed;
    readonly Border box = new() { CornerRadius = new(12), Background = new SolidColorBrush(Microsoft.UI.Colors.Black), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly TextBlock title = new() { FontFamily = Look.Poster, FontSize = 30, TextTrimming = TextTrimming.CharacterEllipsis }, sub = new() { FontSize = 13.5, Opacity = 0.7 }, note = new() { FontSize = 16, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap, MaxWidth = 460, TextAlignment = TextAlignment.Center };
    readonly Button site, next; readonly Grid ground = new() { Background = new SolidColorBrush(Color.FromArgb(255, 6, 6, 8)) };

    public static void Open(List<Tile> all, Tile first) => MainWindow.Now.Over(new Theatre(all, Math.Max(0, all.IndexOf(first))));
    /// The way out: the same place as the back button.
    public static Button Close()
    {
        var b = new Button { Style = Look.Of("Icon"), Content = "\uE711", HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new(12, 8, 0, 0) }; b.Click += (_, _) => MainWindow.Now.Shut();
        Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(b, "Back to the page"); ToolTipService.SetToolTip(b, "Back to the page (Esc)"); return b;
    }
    Theatre(List<Tile> all, int at)
    {
        (this.all, this.at) = (all, at);
        ground.RowDefinitions.Add(new() { Height = new(1, GridUnitType.Star) }); ground.RowDefinitions.Add(new() { Height = GridLength.Auto });
        var foot = new Grid { Margin = new(40, 0, 40, 24), ColumnSpacing = 20 }; foot.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); foot.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); Grid.SetRow(foot, 1);
        site = Look.Button("Open on YouTube", "Small", () => { var t = this.all[this.at]; MainWindow.Now.Shut(); Look.Browse("https://www.youtube.com/watch?v=" + t.Tube); }); next = Look.Button("Next one", "Small", () => Go(1));
        var acts = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, VerticalAlignment = VerticalAlignment.Center, Children = { next, site } }; Grid.SetColumn(acts, 1);
        foot.Children.Add(new StackPanel { Children = { title, sub } }); foot.Children.Add(acts); ground.Children.Add(box); ground.Children.Add(foot); ground.Children.Add(Close());
        ground.SizeChanged += (_, e) => Fit(e.NewSize.Width, e.NewSize.Height); Content = ground; Loaded += (_, _) => _ = Draw();
    }
    void Fit(double w, double h) { var bw = Math.Min(w - 80, (h - 160) * 16 / 9); box.Width = Math.Max(320, bw); box.Height = Math.Max(180, bw * 9 / 16); }
    void Go(int by) { at = (at + by + all.Count) % all.Count; _ = Draw(); }
    async Task Draw()
    {
        var t = all[at]; title.Text = t.Title; sub.Text = t.Sub ?? ""; Look.Show(site, t.Tube is not null); Look.Show(next, all.Count > 1); Empty();
        if (t.Stream is not null)
        {
            film = new MediaPlayerElement { AreTransportControlsEnabled = true, AutoPlay = true, Stretch = Stretch.Uniform, Source = Windows.Media.Core.MediaSource.CreateFromUri(new Uri(t.Stream)) }; film.TransportControls.IsCompact = true; box.Child = film;
            film.MediaPlayer.MediaFailed += (_, _) => Tell("This video could not be played here."); return;
        }
        try
        {
            var env = await CoreWebView2Environment.CreateWithOptionsAsync(null, Keep.Folder(Path.Combine("cache", "web")), new CoreWebView2EnvironmentOptions { AdditionalBrowserArguments = "--autoplay-policy=no-user-gesture-required" });
            if (closed) return;
            var w = web = new WebView2 { DefaultBackgroundColor = Microsoft.UI.Colors.Black }; box.Child = w; await w.EnsureCoreWebView2Async(env); if (closed || web != w) { w.Close(); return; }
            var page = $"http://127.0.0.1:{Engine.Port}/play?v={t.Tube}"; var c = w.CoreWebView2; c.Settings.AreDevToolsEnabled = false; c.Settings.AreDefaultContextMenusEnabled = false; c.Settings.IsStatusBarEnabled = false; c.Settings.AreBrowserAcceleratorKeysEnabled = false;
            c.NewWindowRequested += (_, e) => { e.Handled = true; Look.Browse(e.Uri); }; c.NavigationStarting += (_, e) => { if (e.Uri != page) e.Cancel = true; };
            c.WebMessageReceived += (_, e) => { var m = e.TryGetWebMessageAsString(); if (m == "close") MainWindow.Now.Shut(); else if (m == "blocked") Tell("YouTube does not show this one here. Its owner, an age limit or a filter in your network can be the reason."); };
            c.ContainsFullScreenElementChanged += (_, _) => MainWindow.Now.Full(c.ContainsFullScreenElement); c.Navigate(page);
        }
        catch (Exception)                               // Windows' web view is missing: the browser can do it
        {
            if (closed) return; note.Text = "Videos need Microsoft Edge WebView2, which is not on this PC. The button below opens it in your browser."; box.Child = note;
        }
    }
    void Tell(string why) => DispatcherQueue.TryEnqueue(() => { if (closed) return; Empty(); note.Text = why; box.Child = note; });
    void Empty()
    {
        box.Child = null; if (web is not null) { try { web.Close(); } catch (Exception) { } web = null; }
        if (film is not null) { var p = film.MediaPlayer; film.SetMediaPlayer(null); p?.Dispose(); film = null; }
    }
    public bool Key(VirtualKey k) { if (k == VirtualKey.Escape) { MainWindow.Now.Shut(); return true; } if (k == VirtualKey.Space && film?.MediaPlayer is { } p) { if (p.PlaybackSession.PlaybackState == Windows.Media.Playback.MediaPlaybackState.Playing) p.Pause(); else p.Play(); return true; } return false; }
    public void Land() => (next.Visibility == Visibility.Visible ? next : site).Focus(FocusState.Programmatic);
    public void Closing() { closed = true; Empty(); MainWindow.Now.Full(false); }
}
