using System.Diagnostics.CodeAnalysis;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Hosting;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Windows.System;

namespace Otium;

/// How a tile and a row look and behave, wherever they appear.
public sealed partial class Look : ResourceDictionary
{
    public static readonly bool Motion = new Windows.UI.ViewManagement.UISettings().AnimationsEnabled;
    // These arrive from Windows as "some object". Ahead-of-time compiling would drop their descriptions, and every cast to them would fail.
    [DynamicDependency(All, typeof(Style)), DynamicDependency(All, typeof(DataTemplate)), DynamicDependency(All, typeof(FontFamily)), DynamicDependency(All, typeof(SolidColorBrush))]
    [DynamicDependency(All, typeof(Image)), DynamicDependency(All, typeof(Border)), DynamicDependency(All, typeof(Grid)), DynamicDependency(All, typeof(StackPanel)), DynamicDependency(All, typeof(Microsoft.UI.Xaml.Shapes.Ellipse)), DynamicDependency(All, typeof(MenuFlyoutItem)), DynamicDependency(All, typeof(MenuFlyoutSubItem))]
    [DynamicDependency(All, typeof(Button)), DynamicDependency(All, typeof(ToggleButton)), DynamicDependency(All, typeof(ControlTemplate)), DynamicDependency(All, typeof(RadioButton)), DynamicDependency(All, typeof(TextBox)), DynamicDependency(All, typeof(PasswordBox)), DynamicDependency(All, typeof(ScrollViewer))]
    [DynamicDependency(All, typeof(Microsoft.UI.Windowing.OverlappedPresenter)), DynamicDependency(All, typeof(Windows.Storage.StorageFile))]
    public Look() => InitializeComponent();
    const DynamicallyAccessedMemberTypes All = DynamicallyAccessedMemberTypes.PublicConstructors | DynamicallyAccessedMemberTypes.NonPublicConstructors;
    public static Style Of(string key) => (Style)Application.Current.Resources[key];
    public static DataTemplate TileT => (DataTemplate)Application.Current.Resources["TileT"];
    public static DataTemplate RowT => (DataTemplate)Application.Current.Resources["RowT"];
    public static FontFamily Poster => (FontFamily)Application.Current.Resources["Poster"];

    /// The app's own mark: a sun at rest in a bowl.
    public static Viewbox Mark(double size)
    {
        var bowl = new Microsoft.UI.Xaml.Shapes.Path { Stroke = new SolidColorBrush(Windows.UI.Color.FromArgb(255, 244, 241, 234)), StrokeThickness = 56, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round,
            Data = new PathGeometry { Figures = { new PathFigure { StartPoint = new(28, 106), Segments = { new ArcSegment { Point = new(316, 106), Size = new(144, 144), SweepDirection = SweepDirection.Counterclockwise } } } } } };
        var sun = new Microsoft.UI.Xaml.Shapes.Ellipse { Width = 156, Height = 156, Fill = new SolidColorBrush(Windows.UI.Color.FromArgb(255, 255, 180, 84)) }; Canvas.SetLeft(sun, 94);
        return new Viewbox { Height = size, HorizontalAlignment = HorizontalAlignment.Left, Child = new Canvas { Width = 344, Height = 278, Children = { bowl, sun } } };
    }
    static Tile? At(object el) => ((FrameworkElement)el).DataContext as Tile;
    void OnTile(object sender, RoutedEventArgs e) { if (At(sender) is { } t) MainWindow.Now.Open(t); }
    void OnTileFocus(object sender, RoutedEventArgs e)
    {
        if (At(sender) is not { } t || t.Shape == "thumb" || ((Control)sender).FocusState == FocusState.Pointer) return;
        t.Chosen = true;
        ((UIElement)sender).StartBringIntoView(new BringIntoViewOptions { VerticalAlignmentRatio = 0.5, AnimationDesired = Motion });
    }
    void OnTileBlur(object sender, RoutedEventArgs e) { if (At(sender) is { } t && t.Shape != "thumb") t.Chosen = false; }
    static DispatcherTimer? dwell; static Tile? near;
    void OnTileEnter(object sender, PointerRoutedEventArgs e)
    {
        if (At(sender) is not { } t) return;
        Otium.Motion.Spring((UIElement)sender, t.Shape is "thumb" ? 1.08f : 1.045f); near = t;
        if (t.CanAdd && t.Shape is not ("thumb" or "round") && Cover((UIElement)sender) is { } cover && !cover.Children.OfType<Button>().Any())
        {
            var plus = new Button { Style = Of("Icon"), Width = 36, Height = 36, CornerRadius = new(18), Content = "\uE710", FontSize = 14, IsTabStop = false, Background = new SolidColorBrush(Microsoft.UI.Colors.White), Foreground = new SolidColorBrush(Windows.UI.Color.FromArgb(255, 11, 11, 14)), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Bottom, Margin = new(8) };
            var what = t.Kind == "music" ? "Save it" : t.Kind == "game" ? "Add to wishlist" : "Add to plan"; ToolTipService.SetToolTip(plus, what); Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(plus, what);
            plus.Click += (_, _) => { cover.Children.Remove(plus); _ = Quick(t, new Ask { Op = "add" }); };
            cover.Children.Add(plus); Otium.Motion.FadeIn(plus, 160);
        }
        // Someone who stays on a cover is about to open it: its page is fetched to disk meanwhile. AniList counts every question, so not from there.
        if (t.IsTitle && t.Key is { } k && !k.StartsWith("anilist")) { dwell ??= Dwell(); dwell.Stop(); dwell.Start(); }
        static DispatcherTimer Dwell() { var d = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(420) }; d.Tick += async (_, _) => { d.Stop(); if (near is { Key: { } key }) await Engine.Get("page?full=1&key=" + Uri.EscapeDataString(key), Wire.Default.TitleData); }; return d; }
    }
    void OnTileLeave(object sender, PointerRoutedEventArgs e)
    {
        Otium.Motion.Spring((UIElement)sender, 1f, 0.8f); near = null; dwell?.Stop();
        if (Cover((UIElement)sender) is { } cover) foreach (var b in cover.Children.OfType<Button>().ToList()) cover.Children.Remove(b);
    }
    /// The part of a tile that carries the picture.
    static Grid? Cover(UIElement tile) => tile is Button { Content: StackPanel { Children: [Grid outer, ..] } } ? outer.Children.OfType<Grid>().FirstOrDefault() : null;
    public static Image? Picture(object? tile) => tile is UIElement u && Cover(u) is { } c ? c.Children.OfType<Image>().LastOrDefault() : null;

    /// The tick on a cover jumps when it has just been earned.
    public static void Tick(UIElement tile) { if (Cover(tile)?.Children.OfType<Border>().FirstOrDefault(b => b.Width == 24) is { } tick) Otium.Motion.Pop(tick); }

    /// Something done to a title from its cover, without opening it.
    static async Task Quick(Tile t, Ask a, string? say = null)
    {
        a.Id = t.Id; if (t.Id is null) a.Key = t.Key;
        var fresh = !t.Mine && t.Id is null;
        if (fresh) { t.AddedUid = ""; t.Own(true); if (t.Holder is UIElement el) Tick(el); } else MainWindow.Now.Say(say ?? "Done");       // shown at the click, taken back if it did not work
        var got = await Engine.Post("do", a);
        if (got is not { Ok: true }) { if (fresh) { t.AddedUid = null; t.Own(false); } MainWindow.Now.Say(got?.Error ?? "That did not work. Try again."); return; }
        t.Id = got.Id ?? t.Id;
        if (fresh) { t.AddedUid = got.Uid ?? ""; MainWindow.Now.Added(got, t.Title, t.Kind, say, t.Key, () => { t.Own(false); t.Id = null; t.AddedUid = null; }); } else MainWindow.Now.Changed();
    }
    void OnTileMenu(UIElement sender, ContextRequestedEventArgs e)
    {
        if (At(sender) is not { IsTitle: true } t) return;
        var m = Menu(t); if (e.TryGetPosition(sender, out var at)) m.ShowAt(sender, at); else m.ShowAt((FrameworkElement)sender);
        e.Handled = true;
    }
    public static MenuFlyout Menu(Tile t)
    {
        var m = new MenuFlyout(); void Item(MenuFlyoutItemBase i) => m.Items.Add(i);
        MenuFlyoutItem One(string text, Action go) { var i = new MenuFlyoutItem { Text = text }; i.Click += (_, _) => go(); return i; }
        Item(One("Open", () => MainWindow.Now.Page(t)));
        var game = t.Kind == "game"; var read = t.Kind is "book" or "manga";
        if (!t.Mine) { Item(new MenuFlyoutSeparator()); Item(One(t.Kind == "music" ? "Save it" : game ? "Add to wishlist" : "Add to plan", () => _ = Quick(t, new Ask { Op = "add" }))); }
        if (t.Kind != "music")
        {
            foreach (var (v, l) in new[] { ("planned", ""), ("in_progress", game ? "Playing" : read ? "Reading" : "Watching"), ("completed", game ? "Finished" : read ? "Read" : "Watched"), ("paused", "On hold"), ("dropped", "Dropped") })
                if (l != "") Item(One(l, () => _ = Quick(t, new Ask { Op = "set", Status = v }, $"{t.Title}: {l.ToLower()}")));
            var rate = new MenuFlyoutSubItem { Text = "Rate it" }; for (var n = 10; n > 0; n--) { var v = n; rate.Items.Add(One(n.ToString(), () => _ = Quick(t, new Ask { Op = "set", Rating = v }, $"You gave {t.Title} {v}"))); } Item(rate);
        }
        if (!t.Mine && t.Key is not null) { Item(new MenuFlyoutSeparator()); Item(One("Not for me", () => _ = MainWindow.Now.Never(t.Key, t.Title))); }
        return m;
    }

    public static async void Ready(ItemsRepeater sender, ItemsRepeaterElementPreparedEventArgs e)
    {
        if (sender.ItemsSource is not IReadOnlyList<Tile> list || e.Index >= list.Count) return;
        var (t, el, nth) = (list[e.Index], e.Element, e.Index);        // Windows uses the same message for the next tile, so nothing may be read from it after the wait
        ((FrameworkElement)el).DataContext = t; t.Holder = el;
        if (Motion && !t.Shown) { t.Shown = true; if (t.Shape != "thumb") Otium.Motion.Enter(el, 26, 0, Math.Min(nth, 9) * 32, 420); } else if (Motion) Otium.Motion.Rest(el);
        foreach (var pause in new[] { 0, 2500, 9000 })   // a cover that did not come is asked for twice more, as long as its tile is on screen
        {
            if (pause > 0) await Task.Delay(pause);
            if (!ReferenceEquals(t.Holder, el) || pause > 0 && t.Picture is not null) return;
            var here = Art.Here(t.Cover); var pic = await Art.Load(t.Cover, (int)t.CoverW, () => ReferenceEquals(t.Holder, el));
            if (!ReferenceEquals(t.Holder, el)) return;
            if (pic is not null) { t.Lay(pic); if (!here && Picture(el) is { } img) Otium.Motion.FadeIn(img); return; }
            t.Draw(); if (string.IsNullOrEmpty(t.Cover)) return;
        }
    }
    public static void Gone(ItemsRepeater sender, ItemsRepeaterElementClearingEventArgs e)
    {
        if (At(e.Element) is { } t && ReferenceEquals(t.Holder, e.Element)) { t.Holder = null; t.Picture = null; t.Chosen = false; }
        ((FrameworkElement)e.Element).DataContext = null;
        if (Cover(e.Element) is { } cover) foreach (var b in cover.Children.OfType<Button>().ToList()) cover.Children.Remove(b);
    }
    /// A row rises into place the first time it is seen.
    public static void RowReady(ItemsRepeater sender, ItemsRepeaterElementPreparedEventArgs e)
    {
        if (sender.ItemsSource is not IReadOnlyList<Row> all || e.Index >= all.Count) return;
        var r = all[e.Index]; if (r.Shown) { if (Motion) Otium.Motion.Rest(e.Element); return; }
        r.Shown = true; Otium.Motion.Enter(e.Element, 0, 30, Environment.TickCount64 - r.Born < 900 ? Math.Min(e.Index, 4) * 70 : 0, 520);
    }
    void OnReady(ItemsRepeater sender, ItemsRepeaterElementPreparedEventArgs e) => Ready(sender, e);
    void OnGone(ItemsRepeater sender, ItemsRepeaterElementClearingEventArgs e) => Gone(sender, e);

    void OnMore(object sender, RoutedEventArgs e) { if (((FrameworkElement)sender).Tag is Row { More: { } q }) MainWindow.Now.List(q); }
    static ScrollViewer? Strip(DependencyObject button)
    {
        for (var up = VisualTreeHelper.GetParent(button); up is not null; up = VisualTreeHelper.GetParent(up))
            if (up is StackPanel p && p.Children.Count == 2 && p.Children[1] is ScrollViewer s) return s;
        return null;
    }
    void OnMove(object sender, RoutedEventArgs e)
    {
        if (Strip((DependencyObject)sender) is { } s) s.ChangeView(s.HorizontalOffset + ((string)((FrameworkElement)sender).Tag == "left" ? -1 : 1) * Math.Max(300, s.ViewportWidth - 220), null, null, !Motion);
    }
    static void Arrows(ScrollViewer s)                  // an arrow that leads nowhere is not shown
    {
        if (VisualTreeHelper.GetParent(s) is not StackPanel p || p.Children[0] is not Grid { Children: [.., StackPanel { Children: [_, Button left, Button right] }] }) return;
        var fits = s.ExtentWidth <= s.ViewportWidth + 1;
        left.Visibility = right.Visibility = fits ? Visibility.Collapsed : Visibility.Visible;
        left.IsEnabled = s.HorizontalOffset > 1; right.IsEnabled = s.HorizontalOffset < s.ScrollableWidth - 1;
    }
    void OnRowSize(object sender, SizeChangedEventArgs e) => ((ScrollViewer)sender).DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => Arrows((ScrollViewer)sender));
    void OnRowMoved(object? sender, ScrollViewerViewChangedEventArgs e) { if (!e.IsIntermediate && sender is ScrollViewer s) Arrows(s); }
    /// The wheel over a row belongs to the page. Windows would give it to the row, because a row can only move sideways, and the page would stop there.
    /// So the row steps aside for that one turn of the wheel. Shift, a wheel that tilts, a touchpad and a finger still move the row.
    static void Wheel(object sender, PointerRoutedEventArgs e)
    {
        if (((FrameworkElement)sender).Parent is not ScrollViewer s) return;
        var p = e.GetCurrentPoint(null).Properties; if (p.IsHorizontalMouseWheel) return;
        if (e.KeyModifiers.HasFlag(VirtualKeyModifiers.Shift)) { s.ChangeView(s.HorizontalOffset - p.MouseWheelDelta * 2, null, null); e.Handled = true; return; }
        s.HorizontalScrollMode = ScrollMode.Disabled; s.DispatcherQueue.TryEnqueue(() => s.HorizontalScrollMode = ScrollMode.Enabled);
    }
    void OnWheel(object sender, PointerRoutedEventArgs e) => Wheel(sender, e);
    /// What arrives later above the place you are reading does not push it away. At the top of a page nothing is held, so new things there come into view.
    public static void Hold(ScrollViewer s) => s.ViewChanged += (_, _) => { var to = s.VerticalOffset > 120 ? 0.2 : double.NaN; if (!to.Equals(s.VerticalAnchorRatio)) s.VerticalAnchorRatio = to; };
    /// Something wider than the window, that moves sideways and lets the page scroll past it.
    public static ScrollViewer Across(UIElement content, ScrollBarVisibility bar = ScrollBarVisibility.Hidden)
    {
        var inside = new Grid { Background = Ink(0), Children = { content } }; inside.PointerWheelChanged += Wheel;
        return new() { Content = inside, HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = bar, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    }

    public static Button Button(string text, string style, Action click)
    {
        var b = new Button { Content = text, Style = Of(style) }; b.Click += (_, _) => click(); Press(b); return b;
    }
    /// A button gives way under the finger and springs back.
    public static void Press(ButtonBase b)
    {
        b.AddHandler(UIElement.PointerPressedEvent, new PointerEventHandler((_, _) => Otium.Motion.Spring(b, 0.94f, 0.9f, 30)), true);
        foreach (var up in new[] { UIElement.PointerReleasedEvent, UIElement.PointerCaptureLostEvent, UIElement.PointerCanceledEvent }) b.AddHandler(up, new PointerEventHandler((_, _) => Otium.Motion.Spring(b, 1f, 0.5f)), true);
    }
    public static SolidColorBrush Ink(byte alpha) => new(Windows.UI.Color.FromArgb(alpha, 255, 255, 255));
    public static void Put(TextBlock b, string? s) { b.Text = s ?? ""; b.Visibility = string.IsNullOrEmpty(s) ? Visibility.Collapsed : Visibility.Visible; }
    public static void Show(UIElement e, bool on) => e.Visibility = on ? Visibility.Visible : Visibility.Collapsed;
    /// Opens a folder in Explorer, or shows one file in it.
    public static void Folder(string path, bool one = false)
    {
        if (one ? File.Exists(path) : Directory.Exists(path)) using (System.Diagnostics.Process.Start("explorer.exe", one ? $"/select,\"{path}\"" : $"\"{path}\"")) { }
        else MainWindow.Now.Say("That folder is not there any more.");
    }
    public static async void Browse(string? url)
    {
        if (Uri.TryCreate(url, UriKind.Absolute, out var u) && u.Scheme is "https" or "steam" or "spotify") await Launcher.LaunchUriAsync(u!);
    }
}
