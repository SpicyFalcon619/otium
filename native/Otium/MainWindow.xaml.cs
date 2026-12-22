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
    readonly Stack<(UserControl View, WeakReference<Control>? Focus, Tile? From)> past = new();
    UserControl? view; string mode = ""; bool asleep;

    public MainWindow()
    {
        Now = this;
        InitializeComponent();
        ExtendsContentIntoTitleBar = true; SetTitleBar(Drag);
        AppWindow.TitleBar.PreferredHeightOption = TitleBarHeightOption.Tall;
        var bar = AppWindow.TitleBar; bar.ButtonBackgroundColor = bar.ButtonInactiveBackgroundColor = Color.FromArgb(0, 0, 0, 0); bar.ButtonInactiveForegroundColor = Color.FromArgb(255, 160, 160, 168);
        bar.ButtonForegroundColor = bar.ButtonHoverForegroundColor = bar.ButtonPressedForegroundColor = Color.FromArgb(255, 255, 255, 255); bar.ButtonHoverBackgroundColor = Color.FromArgb(48, 255, 255, 255); bar.ButtonPressedBackgroundColor = Color.FromArgb(80, 255, 255, 255);
        AppWindow.SetIcon(Path.Combine(AppContext.BaseDirectory, "Assets", "otium.ico"));
        var scale = GetDpiForWindow(WinRT.Interop.WindowNative.GetWindowHandle(this)) / 96.0;
        var area = DisplayArea.GetFromWindowId(AppWindow.Id, DisplayAreaFallback.Primary).WorkArea;
        int w = (int)Math.Min(1400 * scale, area.Width * 0.94), h = (int)Math.Min(860 * scale, area.Height * 0.94);
        AppWindow.MoveAndResize(new RectInt32(area.X + (area.Width - w) / 2, area.Y + (area.Height - h) / 2, w, h));
        if (AppWindow.Presenter is OverlappedPresenter p) { p.PreferredMinimumWidth = (int)(880 * scale); p.PreferredMinimumHeight = (int)(620 * scale); }
        pad.Tick += (_, _) => Pad(); pad.Start();
        hush.Tick += (_, _) => Quiet();
        Activated += (_, e) => active = e.WindowActivationState != WindowActivationState.Deactivated;
        VisibilityChanged += (_, e) => { if (e.Visible) Wake(); else Sleep(); };
        AppWindow.Closing += (w, e) => { e.Cancel = true; _ = Leave(); };
        _ = Begin();
    }
    /// The only way out, for the X and for a restart alike. Window.Close() skips the Closing event and crashes on pictures that are still arriving.
    public async Task Leave()
    {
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
        if (State.Fresh) { Put(new WelcomeView()); return; }
#if DEBUG
        if (Environment.GetEnvironmentVariable("EH_AUDIT") is { } where) { Home(); await Tour(where); return; }
#endif
        Home(); Updates.Begin(); _ = Watch(false);
    }
    public async Task Refresh()
    {
        if (await Engine.Get("state", Wire.Default.AppState) is not { } s) return;
        State = s; Art.Folder = s.Img; ProfileButton.Content = s.Name == "" ? new FontIcon { Glyph = "\uE77B", FontSize = 14 } : s.Name[..1].ToUpper();
        Tabs.Children.Clear();
        foreach (var (k, l) in Sections.Where(x => s.Kinds.Contains(x.Key)).Prepend(("home", "Home")))
        {
            var t = new RadioButton { Content = l, Tag = k, GroupName = "m", Style = Look.Of("Tab"), IsChecked = k == mode };
            t.Click += (_, _) => Go(k); Tabs.Children.Add(t);
        }
    }

    /* ------------------------------------------------ moving between screens */
    public void Home() { Choose = null; Bar.Visibility = Visibility.Visible; Go("home"); }
    int Place(string m) => Tabs.Children.Cast<RadioButton>().ToList().FindIndex(t => (string)t.Tag == m);
    void Go(string to)
    {
        Shut(); var way = Math.Sign(Place(to) - Place(mode)); if (view is null || past.Count > 0) way = 0;
        mode = to; old.Clear(); Sound.Stop();
        var gone = Host.Children.Cast<UserControl>().ToList(); foreach (var o in past) if (o.View != view) (o.View as IScreen)?.Sleep();
        past.Clear(); foreach (var g in gone) if (g != view) Host.Children.Remove(g);
        var last = view; Put(new SectionView(to), way * 70, way == 0 ? 20 : 0);
        if (last is not null) After(last, () => { (last as IScreen)?.Sleep(); Host.Children.Remove(last); });
        var tab = Tabs.Children.Cast<RadioButton>().FirstOrDefault(t => (string)t.Tag == to);
        tab?.Focus(tab.FocusState == FocusState.Keyboard ? FocusState.Keyboard : FocusState.Pointer);       // so the page starts at its top; a ring only for those who came by keyboard
    }
    /// The last screen stays under the new one until that has arrived, then it goes.
    async void After(UserControl last, Action then) { last.IsHitTestVisible = false; if (Look.Motion) await Task.Delay(330); last.IsHitTestVisible = true; if (view != last) then(); }
    void Mark()
    {
        var own = view is ProfileView or AccountsView or SearchView;                    // these belong to no section
        foreach (RadioButton t in Tabs.Children) t.IsChecked = !own && (string)t.Tag == mode;
        ProfileButton.Background = view is ProfileView or AccountsView ? Lit : Dim; ProfileButton.Foreground = view is ProfileView or AccountsView ? Ink : Paper; SearchButton.Background = view is SearchView ? Lit : Dim; SearchButton.Foreground = view is SearchView ? Ink : Paper;
        Glide();
    }
    static readonly SolidColorBrush Lit = new(Color.FromArgb(255, 255, 255, 255)), Dim = new(Color.FromArgb(0x26, 255, 255, 255)), Ink = new(Color.FromArgb(255, 11, 11, 14)), Paper = Lit;

    // The white pill behind the tabs glides from one to the next.
    CompositionRoundedRectangleGeometry? pill; ShapeVisual? shape;
    void OnTabs(object sender, SizeChangedEventArgs e) => Glide(true);
    void Glide(bool jump = false)
    {
        var t = Tabs.Children.Cast<RadioButton>().FirstOrDefault(x => x.IsChecked == true); if (t is not null && t.ActualWidth < 1) return;
        if (pill is null)
        {
            var c = ElementCompositionPreview.GetElementVisual(Glow).Compositor; shape = c.CreateShapeVisual(); shape.RelativeSizeAdjustment = Vector2.One; pill = c.CreateRoundedRectangleGeometry(); pill.CornerRadius = new(16);
            var s = c.CreateSpriteShape(pill); s.FillBrush = c.CreateColorBrush(Color.FromArgb(255, 255, 255, 255)); shape.Shapes.Add(s); ElementCompositionPreview.SetElementChildVisual(Glow, shape); jump = true;
        }
        if (shape!.Opacity == 0) jump = true; shape.Opacity = t is null ? 0 : 1; if (t is null) return;
        var at = t.TransformToVisual(Tabs).TransformPoint(default); var (to, size) = (new Vector2((float)at.X, (float)at.Y), new Vector2((float)t.ActualWidth, (float)t.ActualHeight));
        if (jump || !Look.Motion) { pill.StopAnimation("Offset"); pill.StopAnimation("Size"); pill.Offset = to; pill.Size = size; return; }
        SpringVector2NaturalMotionAnimation Way(Vector2 v) { var a = pill.Compositor.CreateSpringVector2Animation(); a.FinalValue = v; a.DampingRatio = 0.78f; a.Period = TimeSpan.FromMilliseconds(52); return a; }
        pill.StartAnimation("Offset", Way(to)); pill.StartAnimation("Size", Way(size));
    }

    void Put(UserControl next, float x = 0, float y = 0)
    {
        if (view is IScreen was) was.Moved -= Tint;
        view = next; Host.Children.Add(next); if (Host.Children.Count > 1) Motion.Enter(next, x, y, 0, 440); ((IScreen)next).Moved += Tint; Tint(); Mark();
        BackButton.Visibility = past.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }
    void Push(UserControl next, Tile? from = null)
    {
        if (view is null) { Put(next); return; }
        var at = FocusManager.GetFocusedElement(Root.XamlRoot) as Control; var last = view;
        past.Push((view, at is null ? null : new(at), from)); Sound.Stop();
        var deep = past.Skip(1).FirstOrDefault().View;
        Put(next, 0, from is null ? 34 : 14); After(last, () => { last.Visibility = Visibility.Collapsed; (deep as IScreen)?.Sleep(); });      // only the last screen keeps its pictures
        DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => { if (view == next) ((IScreen)next).Land(); });
    }
    public bool Back()
    {
        if (past.Count == 0 || view is null) return false;
        var gone = view; if (gone is IScreen v) v.Moved -= Tint; if (gone is TitleView { Face: { } face }) Motion.Take("back", face); Sound.Stop();
        var (last, focus, from) = past.Pop(); last.Visibility = Visibility.Visible; last.IsHitTestVisible = true; view = last; gone.IsHitTestVisible = false; var s = (IScreen)last; s.Moved += Tint; s.Wake(); Tint(); Mark();
        Motion.Leave(gone, 0, 26, () => { (gone as IScreen)?.Sleep(); Host.Children.Remove(gone); });
        BackButton.Visibility = past.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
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
        over = o; Above.Children.Add(o); Above.Visibility = Visibility.Visible; Motion.FadeIn(o, 200); DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => { if (over == o) ((IOver)o).Land(); });
    }
    public void Shut()
    {
        if (over is null) return;
        ((IOver)over).Closing(); over = null; Above.Children.Clear(); Above.Visibility = Visibility.Collapsed; if (under is not null && under.TryGetTarget(out var c) && c.IsLoaded) c.Focus(FocusState.Programmatic); under = null;
    }
    bool filled, active = true;
    /// A video asked for the whole screen, or gives it back.
    public void Full(bool on) { if (on == filled) return; filled = on; Bar.Visibility = on ? Visibility.Collapsed : Visibility.Visible; AppWindow.SetPresenter(on ? AppWindowPresenterKind.FullScreen : AppWindowPresenterKind.Overlapped); }
    /// Nothing is going on in front of the page.
    public bool Calm => active && over is null && !asleep && VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot).Count == 0;

    /// Something changed in your library. The screen in front shows it now, unless it has done so itself; those behind it when you come back to them.
    public void Changed(UserControl? shown = null) { foreach (var p in past) old.Add(p.View); if (view is IScreen s && view != shown) _ = s.Fresh(); }
    readonly HashSet<UserControl> old = [];
    /// "Not for me": gone from every suggestion, with a way back.
    public async Task Never(string? key, string title)
    {
        if (key is null) return;
        if (await Engine.Post("do", new Ask { Op = "no", Key = key }) is not { Ok: true }) { Say("That did not work. Try again."); return; }
        Say($"{title} will not be suggested again", async () => { await Engine.Post("do", new Ask { Op = "forget", Key = key }); Changed(); }); Changed();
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
            if (tell) Say(s.Bad > 0 ? "Updated. An account needs a look, see your profile." : "Every account is up to date"); Changed(tell || view is SectionView { Down: < 40 } ? null : view); break;       // never under the hands of somebody who is reading
        }
        watching = false;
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
        Motion.Take("cover", cover ?? Look.Picture(t.Holder)); Push(new TitleView(t), t);
    }
    public void List(string query) => Push(new ListView_(query));
    public void Accounts() => Push(new AccountsView());
    void OnSearch(object sender, RoutedEventArgs e) { if (view is SearchView s) s.Land(); else Push(new SearchView("")); }
    void OnProfile(object sender, RoutedEventArgs e) { if (view is not ProfileView) Push(new ProfileView()); }
    void OnBack(object sender, RoutedEventArgs e) => Back();

    void Tint()                                         // clear over the picture, solid once the page has moved
    {
        if (view is not IScreen s) return;
        Shade.Background = new SolidColorBrush(s.Ground); Shade.Opacity = Math.Clamp(s.Down / 160, 0, 0.97); Root.Background = Shade.Background;
    }

    /* ------------------------------------------------ short messages */
    readonly DispatcherTimer hush = new() { Interval = TimeSpan.FromSeconds(6) };
    Func<Task>? undo; string undoLabel = "Undo";
    public void Say(string text, Func<Task>? back = null, string label = "Undo")
    {
        ToastText.Text = text; undo = back; undoLabel = label; ToastButton.Content = label; Look.Show(ToastButton, back is not null); var up = Toast.Visibility == Visibility.Visible; Toast.Visibility = Visibility.Visible; if (!up) Motion.Enter(Toast, 0, 60, 0, 420); else Motion.Rest(Toast); hush.Stop(); hush.Start(); said++;
    }
    int said;
    void Quiet() { hush.Stop(); undo = null; var me = said; Motion.Leave(Toast, 0, 50, () => { if (me == said) Toast.Visibility = Visibility.Collapsed; }); }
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
        await new ContentDialog { XamlRoot = Root.XamlRoot, RequestedTheme = ElementTheme.Dark, Title = "New in " + u.Now, Content = new ScrollViewer { Content = list, MaxHeight = 460, Padding = new(0, 0, 14, 0) }, CloseButtonText = "Close", CloseButtonStyle = Look.Of("Act"), CornerRadius = new(18) }.ShowAsync();
    }
    public async Task<bool> Sure(string title, string text, string yes)
    {
        var d = new ContentDialog { XamlRoot = Root.XamlRoot, RequestedTheme = ElementTheme.Dark, Title = title, Content = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, FontSize = 14.5 }, PrimaryButtonText = yes, CloseButtonText = "Not now", PrimaryButtonStyle = Look.Of("Lead"), CloseButtonStyle = Look.Of("Act"), CornerRadius = new(18) };
        return await d.ShowAsync() == ContentDialogResult.Primary;
    }

    /* ------------------------------------------------ keyboard, mouse, controller */
    static bool Typing(object? o) => o is TextBox or PasswordBox or ComboBox;
    static bool Held(VirtualKey k) => InputKeyboardSource.GetKeyStateForCurrentThread(k).HasFlag(CoreVirtualKeyStates.Down);
    void OnEarlyKey(object sender, KeyRoutedEventArgs e)
    {
        if (over is IOver o) { if (FocusManager.GetFocusedElement(Root.XamlRoot) is not Button || e.Key is not (VirtualKey.Enter or VirtualKey.Space)) e.Handled = o.Key(e.Key); return; }
        if (e.Key == VirtualKey.Escape && !(FocusManager.GetFocusedElement(Root.XamlRoot) is ComboBoxItem) && Back()) e.Handled = true;
        else if (e.Key == VirtualKey.F && Held(VirtualKey.Control)) { OnSearch(this, e); e.Handled = true; }
        else if (e.Key == VirtualKey.Left && Held(VirtualKey.Menu)) { Back(); e.Handled = true; }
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
