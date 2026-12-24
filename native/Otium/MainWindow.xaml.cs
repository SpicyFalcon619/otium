using System.Numerics;
using System.Runtime.InteropServices;
using Microsoft.UI.Composition;
using Microsoft.UI.Input;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Hosting;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Windows.Graphics;
using Windows.System;
using Windows.UI;
using Windows.UI.Core;

namespace Otium;

/// The window: the bar on top, the screens under it, and the way back through them.
public sealed partial class MainWindow : Window
{
    public static MainWindow Now { get; private set; } = null!;
    public static readonly (string Key, string Label)[] Sections = [("movie", "Movies"), ("tv", "TV"), ("anime", "Anime"), ("game", "Games"), ("manga", "Manga"), ("book", "Books"), ("music", "Music")];
    public AppState State { get; private set; } = new();
    public Action<Tile>? Choose;                        // while choosing favourites, a tile is picked instead of opened
    readonly Stack<(UserControl View, WeakReference<Control>? Focus, Tile? From, Func<UserControl> Make)> past = new();
    UserControl? view; Func<UserControl> make = null!; string mode = ""; bool asleep;       // how the screen in front is made, should it have to be made anew
    // The bar's own colours. They change with the theme.
    readonly SolidColorBrush ink = new(Microsoft.UI.Colors.White), glow = new(Prefs.Lamp.Color), onGlow = new(Prefs.Dark), veil = new(Color.FromArgb(0x1F, 255, 255, 255)), ground = new(Prefs.Dark); bool? night;
    readonly Face face = new(32); readonly Border dot = new() { Width = 11, Height = 11, CornerRadius = new(5.5), Background = Prefs.Brush, BorderThickness = new(2), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top, Margin = new(0, -2, -2, 0), Visibility = Visibility.Collapsed };
    readonly Microsoft.UI.Xaml.Shapes.Ellipse ring = new() { Width = 38, Height = 38, Margin = new(-3), StrokeThickness = 2, Visibility = Visibility.Collapsed };
    readonly TextBlock word = Look.Caps("Otium", 25); readonly InputNonClientPointerSource edges;

    public MainWindow()
    {
        Now = this;
        InitializeComponent();
        ExtendsContentIntoTitleBar = true; SetTitleBar(Drag);
        AppWindow.TitleBar.PreferredHeightOption = TitleBarHeightOption.Tall;
        AppWindow.TitleBar.ButtonBackgroundColor = AppWindow.TitleBar.ButtonInactiveBackgroundColor = Color.FromArgb(0, 0, 0, 0); Dress();
        dot.BorderBrush = ground; ring.Stroke = ink; edges = InputNonClientPointerSource.GetForWindowId(AppWindow.Id); var mark = Look.Mark(21); mark.VerticalAlignment = VerticalAlignment.Center; word.IsTextScaleFactorEnabled = false;
        Brand.Content = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 11, Children = { mark, word } }; ProfileButton.Content = new Grid { Children = { ring, face, dot } }; Look.Press(ProfileButton); Look.Press(Brand);
        AppWindow.SetIcon(Path.Combine(AppContext.BaseDirectory, "Assets", "otium.ico"));
        var scale = GetDpiForWindow(WinRT.Interop.WindowNative.GetWindowHandle(this)) / 96.0;
        var area = DisplayArea.GetFromWindowId(AppWindow.Id, DisplayAreaFallback.Primary).WorkArea;
        int w = (int)Math.Min(1400 * scale, area.Width * 0.94), h = (int)Math.Min(860 * scale, area.Height * 0.94);
        spot = new RectInt32(area.X + (area.Width - w) / 2, area.Y + (area.Height - h) / 2, w, h); var kept = Place(scale); AppWindow.MoveAndResize(spot);
        if (AppWindow.Presenter is OverlappedPresenter p) { p.PreferredMinimumWidth = (int)(880 * scale); p.PreferredMinimumHeight = (int)(620 * scale); if (kept) p.Maximize(); }
        AppWindow.Changed += (_, e) => { if ((e.DidPositionChange || e.DidSizeChange) && AppWindow.Presenter is OverlappedPresenter { State: OverlappedPresenterState.Restored }) spot = new(AppWindow.Position.X, AppWindow.Position.Y, AppWindow.Size.Width, AppWindow.Size.Height); };
        pad.Tick += (_, _) => Pad(); pad.Start();
        hush.Tick += (_, _) => Quiet();
        Activated += (_, e) => active = e.WindowActivationState != WindowActivationState.Deactivated;
        VisibilityChanged += (_, e) => { if (e.Visible) Wake(); else Sleep(); };
        AppWindow.Closing += (w, e) => { e.Cancel = true; _ = Leave(); };
        _ = Begin();
    }
    /// The window opens where it was closed, as large as it was. Not on a screen that is no longer there, and never larger than the one it is on. True: it filled the screen.
    RectInt32 spot;
    bool Place(double scale)
    {
        if (Environment.GetEnvironmentVariable("EH_AUDIT") is not null || Keep.Numbers("place") is not [var x, var y, var w, var h, var full] || w < 400 || h < 300) return false;
        if (DisplayArea.GetFromRect(new(x, y, w, h), DisplayAreaFallback.None) is not { } on) return full == 1; var a = on.WorkArea; w = Math.Min(Math.Max(w, (int)(880 * scale)), a.Width); h = Math.Min(Math.Max(h, (int)(620 * scale)), a.Height);
        spot = new(Math.Clamp(x, a.X, a.X + a.Width - w), Math.Clamp(y, a.Y, a.Y + a.Height - h), w, h); return full == 1;
    }
    /// The only way out, for the X and for a restart alike. Window.Close() skips the Closing event and crashes on pictures that are still arriving.
    public async Task Leave()
    {
        Keep.Numbers("place", spot.X, spot.Y, spot.Width, spot.Height, AppWindow.Presenter is OverlappedPresenter { State: OverlappedPresenterState.Maximized } ? 1 : 0);
        AppWindow.Hide(); Sound.Stop();
        if (view is TitleView t) await Task.WhenAny(t.Save(), Task.Delay(2000));    // a note you were still typing
        await Task.WhenAny(Updates.Leaving(), Task.Delay(4000));
        TerminateProcess(GetCurrentProcess(), 0);       // the engine finishes on its own
    }

    async Task Begin()
    {
        Bar.Visibility = Visibility.Collapsed; Message.Text = "Opening your library";
        if (await Engine.Start() is { } problem) { Message.Text = problem; return; }
        await Refresh(); Message.Text = "";
        if (State.Fresh) { Put(new WelcomeView(), () => new WelcomeView()); return; }
#if DEBUG
        if (Environment.GetEnvironmentVariable("EH_AUDIT") is { } where) { Home(); await Tour(where); return; }
#endif
        Home(); Updates.Begin(); _ = Watch(false); _ = Attention(); Tell.Begin(); if (State.Cloud) _ = Cloud.Follow();
    }
    public async Task Refresh()
    {
        if (await Engine.Get("state?said=1", Wire.Default.AppState) is not { } s) return; if (s.Mended != "") _ = Tidied(s.Mended);
        State = s; Art.Folder = s.Img; await Prefs.Take(s); face.Show(); List<(string Key, string Label)> tabs = [.. s.Kinds.Select(k => Sections.First(x => x.Key == k))]; if (s.Look.Fun) tabs.Add(("fun", "Lounge"));
        if (Tabs.Children.Count > 0 && Tabs.Children.Cast<RadioButton>().Skip(1).Select(t => (string)t.Tag).SequenceEqual(tabs.Select(t => t.Key))) return;       // the same tabs stay where they are
        Tabs.Children.Clear();
        foreach (var (k, l) in tabs.Prepend(("home", "Home")))
        {
            var t = new RadioButton { Content = l, Tag = k, GroupName = "m", Style = Look.Of("Tab"), IsChecked = k == mode };
            t.Click += (_, _) => Go(k); Tabs.Children.Add(t);
        }
        if (view is null) return; Mark(); if (Place(mode) >= 0) return;
        if (view is SectionView or FunView) Anew(); foreach (var p in past) if (p.View is SectionView or FunView) worn.Add(p.View);        // the section you stand in was switched off: behind it is Home
    }

    /* ------------------------------------------------ the bar */
    void OnBar(object sender, SizeChangedEventArgs e) => Arrange();
    /// The mark stands in line with the page under it, search and you at the right, the sections between them with as much room on one side as on the other. When room gets short, the search becomes its sign, then the name goes, then the mark.
    void Arrange()
    {
        double all = Bar.ActualWidth, tabs = Tabs.ActualWidth; if (all < 10 || tabs < 1) return; const double mark = 26, name = 62, wide = 196, gap = 20;
        var right = Math.Max(138, AppWindow.TitleBar.RightInset / Root.XamlRoot.RasterizationScale) + 14; Tools.Margin = new(0, 0, right, 0); var room = all - right - 44;       // what is left for all but your picture
        double Need(bool field, bool word, bool sun) => 56 + (sun ? mark + (word ? name : 0) + gap : 0) + tabs + gap + (field ? wide : 32);
        var field = Need(true, true, true) <= room; var words = field || Need(false, true, true) <= room; var sun = words || Need(false, false, true) <= room;
        SearchButton.Width = field ? wide : 32; Look.Show(SearchWord, field); Look.Show(SearchKeys, field); Glass.Margin = field ? new(12, 0, 0, 0) : new(9.5, 0, 0, 0); Look.Show(word, words); Look.Show(Brand, sun);
        double from = 56 + mark + (words ? name : 0), free = room - (field ? wide : 32) - from - tabs; Middle.Margin = new(sun ? from + Math.Max(gap, Math.Round(free / 2)) : 56, 0, 0, 0);
        DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, Reach);
    }
    /// Windows moves the window by the bar. The buttons on it are cut out of that, or they would never hear a click.
    void Reach()
    {
        if (Root.XamlRoot is null) return; var k = Root.XamlRoot.RasterizationScale; var holes = new List<RectInt32>();
        void Cut(FrameworkElement e) { if (e.Visibility != Visibility.Visible || e.ActualWidth < 1) return; var r = e.TransformToVisual(Root).TransformBounds(new(0, 0, e.ActualWidth, e.ActualHeight)); holes.Add(new((int)Math.Floor(r.X * k), (int)Math.Floor(r.Y * k), (int)Math.Ceiling(r.Width * k), (int)Math.Ceiling(r.Height * k))); }
        if (over is not null) holes.Add(new((int)(12 * k), (int)(8 * k), (int)(32 * k), (int)(32 * k)));        // the way out of a picture or a video
        else if (Bar.Visibility == Visibility.Visible) foreach (var e in new FrameworkElement[] { BackButton, Brand, Tabs, Tools }) Cut(e);
        edges.SetRegionRects(NonClientRegionKind.Passthrough, [.. holes]);
    }
    /// A dot on your picture: there is news, an account needs a look, or a new version waits.
    public async Task Attention() { if (await Engine.Get("state?full=1", Wire.Default.AppState) is { } s) (State.Bad, State.Todo, State.News) = (s.Bad, s.Todo, s.News); Look.Show(dot, State.Bad > 0 || State.News > 0 || Updates.Now is { State: "ready" or "found" }); }
    void OnProfile(object sender, RoutedEventArgs e)
    {
        var fly = new Flyout { FlyoutPresenterStyle = new Style(typeof(FlyoutPresenter)) { BasedOn = Look.Of("Sheet"), Setters = { new Setter(FrameworkElement.RequestedThemeProperty, Prefs.Theme) } }, Placement = Microsoft.UI.Xaml.Controls.Primitives.FlyoutPlacementMode.BottomEdgeAlignedRight }; var list = new StackPanel { Spacing = 2, XYFocusKeyboardNavigation = XYFocusKeyboardNavigationMode.Enabled };
        Button One(string sign, string text, string? end, Action go)
        {
            var g = new Grid { ColumnSpacing = 14 }; foreach (var w in new[] { GridLength.Auto, new(1, GridUnitType.Star), GridLength.Auto }) g.ColumnDefinitions.Add(new() { Width = w });
            var t = new TextBlock { Text = text, VerticalAlignment = VerticalAlignment.Center, FontWeight = Microsoft.UI.Text.FontWeights.Normal }; var m = new TextBlock { Text = end ?? "", FontSize = 13, Foreground = Prefs.Brush, VerticalAlignment = VerticalAlignment.Center }; Grid.SetColumn(t, 1); Grid.SetColumn(m, 2); g.Children.Add(new FontIcon { Glyph = sign, FontSize = 16, Opacity = 0.9 }); g.Children.Add(t); g.Children.Add(m);
            var b = new Button { Style = Look.Of("Item"), Content = g }; Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(b, end is null ? text : $"{text}, {end}"); b.Click += (_, _) => { fly.Hide(); go(); }; list.Children.Add(b); return b;
        }
        var head = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14, Children = { new Face(48), new StackPanel { VerticalAlignment = VerticalAlignment.Center, MaxWidth = 210, Children = { new TextBlock { Text = State.Name == "" ? "You" : State.Name, FontSize = 16, TextTrimming = TextTrimming.CharacterEllipsis }, new TextBlock { Text = $"{State.Count:N0} titles", FontSize = 13, Opacity = 0.7, FontWeight = Microsoft.UI.Text.FontWeights.Normal } } } } };
        var me = new Button { Style = Look.Of("Item"), Height = 68, Padding = new(10, 0, 10, 0), Content = head }; Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(me, "Your profile"); me.Click += (_, _) => { fly.Hide(); Profile(); }; list.Children.Add(me);
        list.Children.Add(new Border { Height = 1, Background = Look.Ink(0x1C), Margin = new(10, 6, 10, 6) });
        if (Updates.Now is { State: "ready" } u) One("\uE896", u.Stuck != "" ? $"Install version {u.Version}" : $"Restart for version {u.Version}", null, () => _ = u.Stuck != "" ? Updates.ByHand() : Updates.Restart());
        One("\uE77B", "Your profile", null, Profile); var news = One("\uEA8F", "Notifications", New(), Notices); string? New() => State.News > 0 ? $"{State.News:N0} new" : null; One("\uE713", "Settings", null, () => Settings("look")); One("\uE71B", "Accounts", State.Bad > 0 ? State.Bad == 1 ? "1 needs a look" : $"{State.Bad} need a look" : null, Accounts);
        var sites = One("\uE895", "Update my sites", Left(), Sites); string? Left() => State.Todo > 0 ? $"{State.Todo:N0} to do" : null;
        _ = Count(); async Task Count() { await Attention(); Say_(sites, "Update my sites", Left()); Say_(news, "Notifications", New()); }
        static void Say_(Button b, string name, string? end) { if (b.Content is Grid g && g.Children.Last() is TextBlock t) { t.Text = end ?? ""; Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(b, end is null ? name : $"{name}, {end}"); } }
        list.RequestedTheme = Prefs.Theme; fly.Opened += (_, _) => { if (Motion.Up<FlyoutPresenter>(list) is { } p) p.RequestedTheme = Prefs.Theme; };      // the button it hangs on may stand on a dark picture
        fly.Content = list; fly.ShowAt(ProfileButton);
    }
    public void Sites() { if (view is not SitesView) Push(() => new SitesView()); }
    void Profile() { if (view is not ProfileView) Push(() => new ProfileView()); }
    public void Notices() { if (view is NoticesView n) _ = n.Fresh(); else Push(() => new NoticesView()); }
    /// Where a message leads.
    public void Follow(NoticeWay to)
    {
        if (to.Id is not null || to.Key is not null) Page(new Tile { Id = to.Id, Key = to.Key, Kind = to.Kind ?? "", Title = to.Title, Poster = to.Poster, Wide = to.Wide });
        else if (to.Url is not null) Look.Browse(to.Url); else if (to.Go == "profile") Profile(); else if (to.Go is { } part && Place(part) >= 0) Go(part);
    }
    public void Settings(string part) { if (view is SettingsView s) s.Open(part); else { SettingsView.At = part; Push(() => new SettingsView(SettingsView.At)); } }
    public void Accounts() => Settings("accounts");
    public void Pictures(bool round) => Push(() => new PickView(round));
    public void Pick(string list) => Push(() => new FunView(list));
    public void Play(Func<UserControl> game) => Push(game);
    public void Wear(Tile t) => Push(() => new CoverView(t));
    /// A screen has done what it was opened for.
    public void Done(UserControl v) { if (view == v) Back(); }
    void OnBrand(object sender, RoutedEventArgs e) => Go("home");

    /* ------------------------------------------------ moving between screens */
    public void Home() { Choose = null; Bar.Visibility = Visibility.Visible; Go(Place(Prefs.Now.Start) < 0 ? "home" : Prefs.Now.Start); }
    static UserControl Make(string section) => section == "fun" ? new FunView() : new SectionView(section);
    int Place(string m) => Tabs.Children.Cast<RadioButton>().ToList().FindIndex(t => (string)t.Tag == m);
    void Go(string to)
    {
        Shut(); var way = Math.Sign(Place(to) - Place(mode)); if (view is null || past.Count > 0) way = 0;
        mode = to; old.Clear(); Sound.Stop();
        var gone = Host.Children.Cast<UserControl>().ToList(); foreach (var o in past) if (o.View != view) (o.View as IScreen)?.Sleep();
        past.Clear(); foreach (var g in gone) if (g != view) Host.Children.Remove(g);
        var last = view; Put(Make(to), () => Make(Place(mode) < 0 ? mode = "home" : mode), way * 70, way == 0 ? 20 : 0);
        if (last is not null) After(last, () => { (last as IScreen)?.Sleep(); Host.Children.Remove(last); });
        var tab = Tabs.Children.Cast<RadioButton>().FirstOrDefault(t => (string)t.Tag == to);
        tab?.Focus(tab.FocusState == FocusState.Keyboard ? FocusState.Keyboard : FocusState.Pointer);       // so the page starts at its top; a ring only for those who came by keyboard
    }
    /// The last screen stays under the new one until that has arrived, then it goes.
    async void After(UserControl last, Action then) { last.IsHitTestVisible = false; if (Look.Motion) await Task.Delay(330); last.IsHitTestVisible = true; if (view != last) then(); }
    void Mark()
    {
        var own = view is ProfileView or SettingsView or SitesView or NoticesView or SearchView or PickView or CoverView;        // these belong to no section
        foreach (RadioButton t in Tabs.Children) t.IsChecked = !own && (string)t.Tag == mode;
        Look.Show(ring, view is ProfileView or SettingsView or SitesView or NoticesView or PickView); SearchButton.Background = view is SearchView ? glow : veil; SearchButton.Foreground = view is SearchView ? onGlow : ink;
        Glide();
    }

    // The pill behind the tabs, in your colour, glides from one to the next.
    CompositionRoundedRectangleGeometry? pill; CompositionColorBrush? pillInk; ShapeVisual? shape;
    void OnTabs(object sender, SizeChangedEventArgs e) { Glide(true); Arrange(); }
    void Glide(bool jump = false)
    {
        var t = Tabs.Children.Cast<RadioButton>().FirstOrDefault(x => x.IsChecked == true); if (t is not null && t.ActualWidth < 1) return;
        if (pill is null)
        {
            var c = ElementCompositionPreview.GetElementVisual(Glow).Compositor; shape = c.CreateShapeVisual(); shape.RelativeSizeAdjustment = Vector2.One; pill = c.CreateRoundedRectangleGeometry(); pill.CornerRadius = new(16);
            var s = c.CreateSpriteShape(pill); s.FillBrush = pillInk = c.CreateColorBrush(glow.Color); shape.Shapes.Add(s); ElementCompositionPreview.SetElementChildVisual(Glow, shape); jump = true;
        }
        if (shape!.Opacity == 0) jump = true; shape.Opacity = t is null ? 0 : 1; if (t is null) return;
        var at = t.TransformToVisual(Tabs).TransformPoint(default); var (to, size) = (new Vector2((float)at.X, (float)at.Y), new Vector2((float)t.ActualWidth, (float)t.ActualHeight));
        if (jump || !Look.Motion) { pill.StopAnimation("Offset"); pill.StopAnimation("Size"); pill.Offset = to; pill.Size = size; return; }
        SpringVector2NaturalMotionAnimation Way(Vector2 v) { var a = pill.Compositor.CreateSpringVector2Animation(); a.FinalValue = v; a.DampingRatio = 0.78f; a.Period = TimeSpan.FromMilliseconds(52); return a; }
        pill.StartAnimation("Offset", Way(to)); pill.StartAnimation("Size", Way(size));
    }

    void Put(UserControl next, Func<UserControl> how, float x = 0, float y = 0)
    {
        make = how;
        if (view is IScreen was) was.Moved -= Tint;
        view = next; Host.Children.Add(next); if (Host.Children.Count > 1) Motion.Enter(next, x, y, 0, 440); ((IScreen)next).Moved += Tint; Tint(); Mark();
        Way();
    }
    void Way() { Look.Show(BackButton, past.Count > 0); DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, Reach); }
    void Push(Func<UserControl> how, Tile? from = null)
    {
        var next = how(); if (view is null) { Put(next, how); return; }
        var at = FocusManager.GetFocusedElement(Root.XamlRoot) as Control; var last = view;
        past.Push((view, at is null ? null : new(at), from, make)); Sound.Stop();
        var deep = past.Skip(1).FirstOrDefault().View;
        Put(next, how, 0, from is null ? 34 : 14); After(last, () => { last.Visibility = Visibility.Collapsed; (deep as IScreen)?.Sleep(); });      // only the last screen keeps its pictures
        DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => { if (view == next) ((IScreen)next).Land(); });
    }
    public bool Back()
    {
        if (past.Count == 0 || view is null) return false;
        var gone = view; if (gone is IScreen v) v.Moved -= Tint; if (gone is TitleView { Face: { } face }) Motion.Take("back", face); Sound.Stop();
        var (last, focus, from, how) = past.Pop(); make = how;
        if (worn.Remove(last)) { var anew = how(); Host.Children.Insert(Host.Children.IndexOf(last), anew); (last as IScreen)?.Sleep(); Host.Children.Remove(last); old.Remove(last); (last, focus, from) = (anew, null, null); }       // it was drawn with a choice you have changed since
        last.Visibility = Visibility.Visible; last.IsHitTestVisible = true; view = last; gone.IsHitTestVisible = false; var s = (IScreen)last; s.Moved += Tint; s.Wake(); Tint(); Mark();
        Motion.Leave(gone, 0, 26, () => { (gone as IScreen)?.Sleep(); Host.Children.Remove(gone); });
        Way();
        if (gone is TitleView page && from is not null) page.Tell(from); if (old.Remove(last)) _ = s.Fresh();
        if (past.Count > 0 && past.Peek().View is IScreen near) near.Wake();
        last.UpdateLayout(); DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => Motion.Give("back", Look.Picture(from?.Holder)));      // the cover flies back to its shelf
        if (focus is not null && focus.TryGetTarget(out var c) && c.IsLoaded) c.Focus(FocusState.Programmatic);
        return true;
    }

    /* ------------------------------------------------ what lies over everything: pictures and videos */
    UserControl? over; WeakReference<Control>? under;
    public void Over(UserControl o)
    {
        Shut(); Sound.Stop(); under = FocusManager.GetFocusedElement(Root.XamlRoot) is Control c ? new(c) : null;
        over = o; Above.Children.Add(o); Above.Visibility = Visibility.Visible; Reach(); Motion.FadeIn(o, 200); DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => { if (over == o) ((IOver)o).Land(); });
    }
    public void Shut()
    {
        if (over is null) return;
        ((IOver)over).Closing(); over = null; Above.Children.Clear(); Above.Visibility = Visibility.Collapsed; Reach(); if (under is not null && under.TryGetTarget(out var c) && c.IsLoaded) c.Focus(FocusState.Programmatic); under = null;
    }
    bool filled, active = true;
    /// A video asked for the whole screen, or gives it back.
    public void Full(bool on) { if (on == filled) return; filled = on; Bar.Visibility = on ? Visibility.Collapsed : Visibility.Visible; AppWindow.SetPresenter(on ? AppWindowPresenterKind.FullScreen : AppWindowPresenterKind.Overlapped); }
    /// Nothing is going on in front of the page.
    public bool Calm => active && over is null && !asleep && VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot).Count == 0;

    /// Something changed in your library. The screen in front shows it now, unless it has done so itself; those behind it when you come back to them.
    public void Changed(UserControl? shown = null) { foreach (var p in past) old.Add(p.View); if (view is IScreen s && view != shown) _ = s.Fresh(); }
    readonly HashSet<UserControl> old = [], worn = [];
    /// Sizes, colours or the order of things were changed in Settings: the screens behind it are made anew when you come back to them.
    public void Worn() { foreach (var p in past) worn.Add(p.View); }
    /// "Not for me": gone from every suggestion, with a way back.
    public async Task Never(string? key, string title)
    {
        if (key is null) return;
        if (await Engine.Post("do", new Ask { Op = "no", Key = key }) is not { Ok: true }) { Say("That did not work. Try again."); return; }
        Say($"{title} will not be suggested again", async () => { await Engine.Post("do", new Ask { Op = "forget", Key = key }); Changed(); }); Changed();
    }
    /// Another PC of yours has brought something: new titles and ratings, or another colour, theme or picture.
    public async Task Arrived()
    {
        if (view is WelcomeView) return; var (light, was) = (Prefs.Light, System.Text.Json.JsonSerializer.Serialize(State.Look, Wire.Default.LookData)); await Refresh();
        if (Prefs.Light != light) Anew(); else { if (System.Text.Json.JsonSerializer.Serialize(State.Look, Wire.Default.LookData) != was) Worn(); Changed(); }
    }
    /// The accounts are being read. When that is done, what they brought is shown.
    public async Task Watch(bool tell)
    {
        if (watching) return; watching = true; var saw = false;
        for (var i = 0; i < 400; i++)
        {
            await Task.Delay(i < 8 ? 1500 : 3000); if (await Engine.Get("state?full=1", Wire.Default.AppState) is not { } s) break;
            if (s.Busy) { saw = true; continue; }
            if (!saw && i < 8) continue; if (!saw) break;
            if (tell) Say(s.Bad > 0 ? "Updated. An account needs a look, see Accounts under your picture." : "Every account is up to date"); Changed(tell || view is SectionView { Down: < 40 } ? null : view); break;       // never under the hands of somebody who is reading
        }
        watching = false; await Attention();
    }
    bool watching;

    public void Open(Tile t)
    {
        if (t.Do is not null) { t.Do(t); return; }
        if (Choose is not null && view is WelcomeView) { Choose(t); return; }
        if (view is SectionView s && s.Pick(t)) return;
        if (t.More is not null) { List(t.More); return; }
        if (t.Link is not null) { Look.Browse(t.Link); return; }
        Page(t);
    }
    public void Page(Tile t, UIElement? cover = null)
    {
        if (t.Id is null && t.Key is null) return;
        Motion.Take("cover", cover ?? Look.Picture(t.Holder)); Push(() => new TitleView(t), t);
    }
    public void List(string query) => Push(() => new ListView_(query));
    void OnSearch(object sender, RoutedEventArgs e) { if (view is SearchView s) s.Land(); else Push(() => new SearchView("")); }
    void OnBack(object sender, RoutedEventArgs e) => Back();

    /// In the dark the bar is clear over the picture and solid once the page has moved. In the light it is a light bar everywhere: over a picture it is frosted glass, so nothing dark ever stands behind its words.
    void Tint()
    {
        if (view is not IScreen s) return;
        var glass = Prefs.Light && s.Night; var c = s.Night && !Prefs.Light ? s.Scrim : s.Ground; Root.Background = new SolidColorBrush(s.Ground); Suit(!Prefs.Light);
        if (glass) { frost.TintColor = frost.FallbackColor = c; if (Shade.Background != frost) Shade.Background = frost; } else Shade.Background = new SolidColorBrush(c);
        Shade.Opacity = glass ? 1 : Math.Clamp(s.Down / 160, 0, 0.97);
    }
    readonly AcrylicBrush frost = new() { TintOpacity = 0.72, TintLuminosityOpacity = 0.9 };
    /// The bar in white, or in ink.
    void Suit(bool dark)
    {
        if (night == dark) return; night = dark; Bar.RequestedTheme = dark ? ElementTheme.Dark : ElementTheme.Light; byte v = dark ? (byte)255 : (byte)23;
        ink.Color = Color.FromArgb(255, v, v, dark ? v : (byte)27); veil.Color = dark ? Color.FromArgb(0x1F, 255, 255, 255) : Color.FromArgb(0x13, 20, 18, 26); ground.Color = dark ? Prefs.Dark : Prefs.Room; Glows();
        var bar = AppWindow.TitleBar; bar.ButtonForegroundColor = bar.ButtonHoverForegroundColor = bar.ButtonPressedForegroundColor = ink.Color; bar.ButtonInactiveForegroundColor = dark ? Color.FromArgb(255, 160, 160, 168) : Color.FromArgb(255, 120, 120, 128);
        bar.ButtonHoverBackgroundColor = Color.FromArgb(48, v, v, v); bar.ButtonPressedBackgroundColor = Color.FromArgb(80, v, v, v);
    }
    /// Your colour in the bar: behind the section you are in, and on the search while you are there.
    public void Glows() { glow.Color = night == false ? Prefs.Accent : Prefs.Lamp.Color; if (pillInk is not null) pillInk.Color = glow.Color; }
    /// The theme, for everything that is not made anew with it.
    public void Dress() { Root.RequestedTheme = Prefs.Theme; if (view is null) { Root.Background = new SolidColorBrush(Prefs.Light ? Prefs.Room : Prefs.Dark); Suit(!Prefs.Light); } }
    /// Much of a screen is painted by hand, so another theme makes the one in front anew, where it stands; those behind it follow when you come back to them.
    public void Anew()
    {
        Worn(); if (view is not { } last || make is null) return; var next = make(); if (last is IScreen s) { s.Moved -= Tint; s.Sleep(); }
        Host.Children.Insert(Host.Children.IndexOf(last), next); Host.Children.Remove(last); view = next; ((IScreen)next).Moved += Tint; Tint(); Mark(); ((IScreen)next).Land();
    }

    /* ------------------------------------------------ short messages */
    readonly DispatcherTimer hush = new() { Interval = TimeSpan.FromSeconds(6) };
    Func<Task>? undo; string undoLabel = "Undo";
    public void Say(string text, Func<Task>? back = null, string label = "Undo")
    {
        ToastText.Text = text; undo = back; undoLabel = label; ToastButton.Content = label; Look.Show(ToastButton, back is not null); var up = Toast.Visibility == Visibility.Visible; Toast.Visibility = Visibility.Visible; if (!up) Motion.Enter(Toast, 0, 60, 0, 420); else Motion.Rest(Toast); hush.Stop(); hush.Start(); said++;
    }
    int said;
    /// What was said has been overtaken by what is on the screen now.
    public void Hush() { hush.Stop(); undo = null; said++; Toast.Visibility = Visibility.Collapsed; }
    void Quiet() { hush.Stop(); undo = null; var me = said; Motion.Leave(Toast, 0, 50, () => { if (me == said) Toast.Visibility = Visibility.Collapsed; }); }
    /// A damaged file was mended. Said once the first screen stands, and long enough to be read.
    async Task Tidied(string text) { await Task.Delay(1500); Say(text); hush.Stop(); hush.Interval = TimeSpan.FromSeconds(14); hush.Start(); hush.Interval = TimeSpan.FromSeconds(6); }
    async void OnToast(object sender, RoutedEventArgs e) { var u = undo; Quiet(); if (u is not null) await u(); }
    /// After adding: say so, and offer to take it back.
    public void Added(Answer a, string title, string kind, string? say = null, string? key = null, Action? after = null, UserControl? shown = null)
    {
        Changed(shown);
        if (a.Already) { Say($"{title} is already in your library"); return; }
        Say(say ?? (kind == "music" ? $"Saved {title}" : kind == "game" ? $"{title} is on your wishlist" : $"{title} is on your plan"), key is null || a.Uid is null ? null : async () => { await Engine.Post("do", new Ask { Op = "undo", Key = key, Uid = a.Uid }); after?.Invoke(); Changed(); });
    }
    /// What a new version brought.
    public async void News(UpdateData? u)
    {
        if (u is null) return; var list = new StackPanel { Spacing = 10, Width = 480 };
        foreach (var n in u.News.Count > 0 ? u.News : ["Small repairs."]) list.Children.Add(new TextBlock { Text = n.StartsWith("- ") ? n[2..] : n.TrimStart('#', ' '), TextWrapping = TextWrapping.Wrap, FontSize = 14.5, LineHeight = 22, FontWeight = n.StartsWith('#') ? Microsoft.UI.Text.FontWeights.SemiBold : Microsoft.UI.Text.FontWeights.Normal });
        await new ContentDialog { XamlRoot = Root.XamlRoot, RequestedTheme = Prefs.Theme, Title = "New in " + u.Now, Content = new ScrollViewer { Content = list, MaxHeight = 460, Padding = new(0, 0, 14, 0) }, CloseButtonText = "Close", CloseButtonStyle = Look.Of("Act"), CornerRadius = new(18) }.ShowAsync();
    }
    public async Task<bool> Sure(string title, string text, string yes)
    {
        var d = new ContentDialog { XamlRoot = Root.XamlRoot, RequestedTheme = Prefs.Theme, Title = title, Content = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, FontSize = 14.5 }, PrimaryButtonText = yes, CloseButtonText = "Not now", PrimaryButtonStyle = Look.Of("Lead"), CloseButtonStyle = Look.Of("Act"), CornerRadius = new(18) };
        return await d.ShowAsync() == ContentDialogResult.Primary;
    }

    /* ------------------------------------------------ keyboard, mouse, controller */
    static bool Typing(object? o) => o is TextBox or PasswordBox or ComboBox or Slider;
    static bool Held(VirtualKey k) => InputKeyboardSource.GetKeyStateForCurrentThread(k).HasFlag(CoreVirtualKeyStates.Down);
    /// Somebody is moving from one thing to the next with the keys or the controller. Only then the page follows; when a button is taken away and Windows hands the keyboard to a cover further down, it stays where it is.
    public bool Walking => Environment.TickCount64 - walked < 500;
    long walked = -1000;
    void OnEarlyKey(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key is VirtualKey.Tab or VirtualKey.Left or VirtualKey.Right or VirtualKey.Up or VirtualKey.Down) walked = Environment.TickCount64;
        if (over is IOver o) { if (FocusManager.GetFocusedElement(Root.XamlRoot) is not Button || e.Key is not (VirtualKey.Enter or VirtualKey.Space)) e.Handled = o.Key(e.Key); return; }
        if (e.Key == VirtualKey.Escape && !(FocusManager.GetFocusedElement(Root.XamlRoot) is ComboBoxItem) && Back()) e.Handled = true;
        else if (e.Key == VirtualKey.F && Held(VirtualKey.Control)) { OnSearch(this, e); e.Handled = true; }
        else if (e.Key == VirtualKey.Left && Held(VirtualKey.Menu)) { Back(); e.Handled = true; }
        else if (!Typing(FocusManager.GetFocusedElement(Root.XamlRoot)) && !Held(VirtualKey.Control) && !Held(VirtualKey.Menu) && Host.Visibility == Visibility.Visible && view is IScreen s && FocusManager.GetFocusedElement(Root.XamlRoot) is var on && !(on is FrameworkElement f && Inside(f, Bar)) && on is not ComboBoxItem && s.Key(e.Key)) e.Handled = true;
        else if (e.Key == VirtualKey.Enter && FocusManager.GetFocusedElement(Root.XamlRoot) is RadioButton choice) { Press(choice); e.Handled = true; }
        else if (e.Key is VirtualKey.Left or VirtualKey.Up or VirtualKey.Right or VirtualKey.Down && !Held(VirtualKey.Shift) && !Held(VirtualKey.Control) && FocusManager.GetFocusedElement(Root.XamlRoot) is Button or RadioButton)      // tabs and choices would keep these keys to themselves
            e.Handled = Step(e.Key switch { VirtualKey.Left => FocusNavigationDirection.Left, VirtualKey.Right => FocusNavigationDirection.Right, VirtualKey.Up => FocusNavigationDirection.Up, _ => FocusNavigationDirection.Down });
    }
    static void Press(FrameworkElement on)
    {
        if (on is RadioButton r) ((Microsoft.UI.Xaml.Automation.Provider.ISelectionItemProvider)new Microsoft.UI.Xaml.Automation.Peers.RadioButtonAutomationPeer(r)).Select();
        else if (on is Button b) ((Microsoft.UI.Xaml.Automation.Provider.IInvokeProvider)new Microsoft.UI.Xaml.Automation.Peers.ButtonAutomationPeer(b)).Invoke();
    }
    /// One step with the arrows or the controller. Sideways stays in the row; up from the top reaches the tabs; the page follows.
    bool Step(FocusNavigationDirection go)
    {
        walked = Environment.TickCount64;
        if (over is IOver o) return o.Key(go switch { FocusNavigationDirection.Left => VirtualKey.Left, FocusNavigationDirection.Right => VirtualKey.Right, FocusNavigationDirection.Up => VirtualKey.Up, _ => VirtualKey.Down });
        if (FocusManager.GetFocusedElement(Root.XamlRoot) is not FrameworkElement at) return FocusManager.TryMoveFocus(FocusNavigationDirection.Down, new FindNextElementOptions { SearchRoot = Host });
        var inBar = Inside(at, Bar); var side = go is FocusNavigationDirection.Left or FocusNavigationDirection.Right;
        if (inBar && go == FocusNavigationDirection.Up) return true;
        var next = FocusManager.FindNextElement(go, new FindNextElementOptions { SearchRoot = inBar && side ? Bar : Host }) as Control;
        if (next is not null && side && !Level(at, next)) next = null;
        if (next is null && go == FocusNavigationDirection.Up && !inBar && view!.GetType() != typeof(WelcomeView)) next = Tabs.Children.Cast<RadioButton>().FirstOrDefault(t => (string)t.Tag == mode);
        return next?.Focus(FocusState.Keyboard) ?? side;                                  // at the end of a row an arrow does nothing
    }
    static bool Inside(DependencyObject? it, DependencyObject what) { for (; it is not null; it = VisualTreeHelper.GetParent(it)) if (ReferenceEquals(it, what)) return true; return false; }
    bool Level(FrameworkElement a, FrameworkElement b)
    {
        double A = a.TransformToVisual(Root).TransformPoint(default).Y, B = b.TransformToVisual(Root).TransformPoint(default).Y;
        return A < B + b.ActualHeight && B < A + a.ActualHeight;
    }
    void OnKey(object sender, KeyRoutedEventArgs e)
    {
        if (Typing(e.OriginalSource) || over is not null || Bar.Visibility != Visibility.Visible) return;
        var n = e.Key - VirtualKey.Number1;
        if (n >= 0 && n < Tabs.Children.Count) { Go((string)((RadioButton)Tabs.Children[n]).Tag); e.Handled = true; }
        else if (e.Key == VirtualKey.F11) { AppWindow.SetPresenter(AppWindow.Presenter.Kind == AppWindowPresenterKind.FullScreen ? AppWindowPresenterKind.Overlapped : AppWindowPresenterKind.FullScreen); e.Handled = true; }
        else if (e.Key == VirtualKey.Back) { Back(); e.Handled = true; }
    }
    void OnPress(object sender, PointerRoutedEventArgs e) { if (e.GetCurrentPoint(Root).Properties.IsXButton1Pressed) { if (over is not null) Shut(); else Back(); e.Handled = true; } }

    readonly DispatcherTimer pad = new() { Interval = TimeSpan.FromSeconds(2) };      // looked for every 2 seconds, read quickly only while one is in use
    ushort held; long repeatAt;
    void Pad()
    {
        var on = XInputGetState(0, out var x) == 0;
        var want = TimeSpan.FromMilliseconds(on && !asleep ? 33 : 2000); if (pad.Interval != want) pad.Interval = want;
        if (!on || asleep || GetForegroundWindow() != WinRT.Interop.WindowNative.GetWindowHandle(this)) return;
        var b = x.Buttons; const short far = 18000;
        if (x.LY > far) b |= 1; if (x.LY < -far) b |= 2; if (x.LX < -far) b |= 4; if (x.LX > far) b |= 8;
        var now = Environment.TickCount64; var fresh = (ushort)(b & ~held);
        if ((b & 15) != 0 && (b & 15) == (held & 15) && now >= repeatAt) { fresh |= (ushort)(b & 15); repeatAt = now + 140; } else if ((fresh & 15) != 0) repeatAt = now + 420;
        held = b;
        var go = (fresh & 1) != 0 ? FocusNavigationDirection.Up : (fresh & 2) != 0 ? FocusNavigationDirection.Down : (fresh & 4) != 0 ? FocusNavigationDirection.Left : (fresh & 8) != 0 ? FocusNavigationDirection.Right : FocusNavigationDirection.None;
        if (go != FocusNavigationDirection.None) Step(go);
        if ((fresh & 0x1000) != 0 && FocusManager.GetFocusedElement(Root.XamlRoot) is FrameworkElement f) Press(f);   // A
        if ((fresh & 0x2000) != 0) { if (over is not null) { Shut(); return; } Back(); } if (over is not null) return;                                                                            // B
        if ((fresh & 0x8000) != 0) OnSearch(this, new());                                                             // Y
        if ((fresh & 0x300) != 0 && Tabs.Children.Count > 0)                                                          // shoulders
        {
            var i = Tabs.Children.Cast<RadioButton>().ToList().FindIndex(c => (string)c.Tag == mode) + ((fresh & 0x200) != 0 ? 1 : -1);
            if (i >= 0 && i < Tabs.Children.Count) Go((string)((RadioButton)Tabs.Children[i]).Tag);
        }
    }

    /* ------------------------------------------------ out of sight, out of memory */
    void Sleep()
    {
        asleep = true; Shut(); (view as IScreen)?.Sleep(); foreach (var o in past) (o.View as IScreen)?.Sleep();
        _ = Trim();
    }
    async Task Trim()                                   // the pictures leave a moment after the screens let go of them, so once now and once when they are gone
    {
        foreach (var wait in new[] { 60, 1500, 4000 })
        {
            await Task.Delay(wait); if (!asleep) return;
            GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect(); SetProcessWorkingSetSize(GetCurrentProcess(), -1, -1);
        }
    }
    void Wake() { if (!asleep) return; asleep = false; (view as IScreen)?.Wake(); }

    [StructLayout(LayoutKind.Sequential)] struct PadState { public uint Packet; public ushort Buttons; public byte LT, RT; public short LX, LY, RX, RY; }
    [LibraryImport("xinput1_4.dll")] private static partial uint XInputGetState(uint user, out PadState state);
    [LibraryImport("user32.dll")] private static partial nint GetForegroundWindow();
    [LibraryImport("user32.dll")] private static partial uint GetDpiForWindow(nint hwnd);
    [LibraryImport("kernel32.dll")] private static partial nint GetCurrentProcess();
    [LibraryImport("kernel32.dll")][return: MarshalAs(UnmanagedType.Bool)] private static partial bool TerminateProcess(nint process, uint code);
    [LibraryImport("kernel32.dll")][return: MarshalAs(UnmanagedType.Bool)] private static partial bool SetProcessWorkingSetSize(nint process, nint min, nint max);
}
