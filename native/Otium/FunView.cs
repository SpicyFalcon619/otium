using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.System;
using Windows.UI;

namespace Otium;

/// The Lounge: a reel that picks something for you, and under it three small games. Opened from a list, it draws from that list alone.
public sealed partial class FunView : UserControl, IScreen
{
    static string from = "plan", kind = "", genre = "", mood = "";          // as you left it, until the app is closed
    readonly string? list; FunData? data; SpinData? now; Task<SpinData?>? next; Tile? won; bool asleep, busy; double wasAt; int turn;
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly Grid root = new(), stage = new() { RequestedTheme = Prefs.Theme }; readonly Reel reel = new();
    readonly ImageBrush scene = new() { Stretch = Stretch.UniformToFill, AlignmentY = AlignmentY.Top }; readonly Microsoft.UI.Xaml.Shapes.Rectangle back = new() { IsHitTestVisible = false }; readonly GradientStop top = new() { Offset = 0 }, middle = new() { Offset = 0.45 }, end = new() { Offset = 1 };
    readonly StackPanel tools = new() { Orientation = Orientation.Horizontal, Spacing = 8 }, acts = new() { Orientation = Orientation.Horizontal, Spacing = 10, HorizontalAlignment = HorizontalAlignment.Center }, about = new() { Spacing = 5, HorizontalAlignment = HorizontalAlignment.Center, MinHeight = 108, MaxWidth = 860 };
    readonly StackPanel others = new() { Orientation = Orientation.Horizontal, Spacing = 34 }; readonly TextBlock title = new() { Text = "Shuffle", FontFamily = Look.Poster, FontSize = 54 }, name = new() { FontFamily = Look.Poster, FontSize = 42, LineHeight = 44, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextAlignment = TextAlignment.Center, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis },
        meta = new() { FontSize = 15, Opacity = 0.86, TextAlignment = TextAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis }, why = new() { FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextAlignment = TextAlignment.Center, TextWrapping = TextWrapping.Wrap };
    readonly Button go, more, add, no; readonly StackPanel games = new() { Spacing = 14, Margin = new(56, 26, 56, 34) }; readonly Grid cards = new() { ColumnSpacing = 16 }; readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, Layout = new Shelving() }; readonly System.Collections.ObjectModel.ObservableCollection<Row> lines = [];
    public Color Scrim { get; private set; } = Prefs.Light ? Prefs.Room : Prefs.Dark;
    public Color Ground { get; private set; } = Prefs.Light ? Prefs.Room : Prefs.Dark;
    public bool Night => scroll.VerticalOffset < stage.ActualHeight - 56;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public FunView(string? list = null)
    {
        this.list = list; others.Children.Add(title); go = Look.Button("Shuffle", "Lead", () => _ = Spin()); more = Look.Button("More about it", "Act", Open); add = Look.Button("Add to plan", "Act", Add); no = Look.Button("Not for me", "Act", No); go.MinWidth = 150;
        foreach (var b in new[] { go, more, add, no }) acts.Children.Add(b); foreach (var b in new[] { more, add, no }) Look.Show(b, false); foreach (var t in new[] { name, meta, why }) about.Children.Add(t);
        var words = new StackPanel { Children = { new StackPanel { Margin = new(56, 62, 56, 0), Spacing = 14, Children = { Look.Across(others), Look.Across(tools) } }, new Border { Height = 18 }, reel, new Border { Height = 12 }, new Border { Padding = new(56, 0, 56, 0), Child = about }, new Border { Height = 14 }, acts, new Border { Height = 34 } } };
        back.Fill = scene; stage.Children.Add(back); stage.Children.Add(new Microsoft.UI.Xaml.Shapes.Rectangle { IsHitTestVisible = false, Fill = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(0, 1), GradientStops = { top, middle, end } } }); stage.Children.Add(words);
        for (var i = 0; i < 3; i++) cards.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); games.Children.Add(new TextBlock { Text = "Something short", Style = Look.Of("Head") }); games.Children.Add(cards); Look.Show(games, false);
        rows.ItemsSource = lines; scroll.Content = new StackPanel { Children = { stage, games, rows, new Border { Height = 30 } } }; root.Children.Add(scroll); Content = root; scroll.ViewChanged += (_, _) => Moved?.Invoke(); stage.SizeChanged += (_, _) => Moved?.Invoke();
        reel.Chosen += Open; SizeChanged += (_, _) => Snug(); SizeChanged += (_, e) => reel.Fit(Math.Clamp((e.NewSize.Height - 440) / 1.16, 170, 330)); reel.Fit(279); Paint(Prefs.Read("#8A8A98")); Say(null); reel.Blank(list?.Contains("kind=music") == true); _ = Load();
    }
    void Paint(Color c)
    {
        // Behind the reel lies the picture of what it shows, held back until every word on it can be read: by night in the dark, by day in the light.
        var of = Prefs.Plain ? Prefs.Read(Prefs.Now.Accent) : c; Ground = Prefs.Ground(of); Scrim = Prefs.Light ? Ground : Prefs.Under(of); Color A(byte a) => Color.FromArgb(a, Scrim.R, Scrim.G, Scrim.B); (top.Color, middle.Color, end.Color) = Prefs.Light ? (A(0xE4), A(0xD0), A(255)) : (A(0xD6), A(0xB8), A(255)); stage.Background = new SolidColorBrush(Scrim); root.Background = new SolidColorBrush(Ground);
        why.Foreground = new SolidColorBrush(Prefs.On(c, 5.8)); Moved?.Invoke();
    }

    async Task Load()
    {
        if (list is null) { if (await Engine.Get("fun", Wire.Default.FunData) is { Error: null } d) { data = d; if (kind != "" && !d.Kinds.Any(k => k.Value == kind)) kind = ""; Tools(d); Games(d); } }
        else { tools.Children.Add(new TextBlock { Text = "Getting the list", Style = Look.Of("Soft"), Height = 20 }); }
        await Fill();
    }
    void Tools(FunData d)
    {
        tools.Children.Clear(); foreach (var (v, l) in new[] { ("plan", "On my plan"), ("new", "Something new"), ("again", "Worth another time") }) { var p = new RadioButton { Content = l, Style = Look.Of("Pill"), GroupName = "draw" + GetHashCode(), IsChecked = v == from, VerticalAlignment = VerticalAlignment.Center }; p.Click += (_, _) => { if (from == v) return; from = v; _ = Fill(); }; tools.Children.Add(p); }
        tools.Children.Add(new Border { Width = 10 });
        ComboBox Box(string what, string all, List<Choice> of, string value, Action<string> to, Func<bool>? asked = null)
        {
            var b = new ComboBox { Height = 36, CornerRadius = new(18), Padding = new(16, 0, 0, 0), FontSize = 13.5, MinWidth = 128, BorderThickness = new(0), VerticalAlignment = VerticalAlignment.Center }; AutomationProperties.SetName(b, what); b.Items.Add(new ComboBoxItem { Content = all, Tag = "" }); foreach (var o in of) b.Items.Add(new ComboBoxItem { Content = o.Label, Tag = o.Value });
            b.SelectedIndex = of.FindIndex(o => o.Value == value) + 1; b.SelectionChanged += (_, _) => { if (asked?.Invoke() == false) return; to((b.SelectedItem as ComboBoxItem)?.Tag as string ?? ""); _ = Fill(); }; return b;
        }
        tools.Children.Add(Box("What", "Anything", d.Kinds, kind, v => { if ((kind == "music") != (v == "music")) genre = ""; kind = v; Moody(); })); tools.Children.Add(genres = Box("Genre", "Any genre", [], "", v => { if (!filling) genre = v; }, () => !filling)); tools.Children.Add(moods = Box("Mood", "Any mood", d.Moods, mood, v => mood = v)); Moody(); Snug();
    }
    /// In the narrowest window the whole line still fits.
    void Snug()
    {
        var tight = ActualWidth is > 0 and < 960; tools.Spacing = tight ? 5 : 8; foreach (var g in tools.Children.OfType<Border>()) g.Width = tight ? 0 : 10;
        foreach (var b in tools.Children.OfType<ComboBox>()) { b.MinWidth = tight ? 96 : 128; b.Padding = new(tight ? 12 : 16, 0, 0, 0); }
    }
    ComboBox? genres, moods; bool filling;
    /// Songs have a genre, but nobody says what mood they are.
    void Moody() { if (moods is null) return; Look.Show(moods, kind != "music"); if (kind == "music") mood = ""; else mood = (moods.SelectedItem as ComboBoxItem)?.Tag as string ?? ""; }
    /// The genres there are among what can be drawn now, each with how many titles it leaves.
    void Fill(List<Choice> of)
    {
        if (genres is not { } b || b.IsDropDownOpen) return; filling = true; b.Items.Clear(); b.Items.Add(new ComboBoxItem { Content = "Any genre", Tag = "" }); foreach (var o in of) b.Items.Add(new ComboBoxItem { Content = o.Label, Tag = o.Value });
        b.SelectedIndex = of.FindIndex(o => o.Value == genre) + 1; Look.Show(b, of.Count > 1 || genre != ""); filling = false;
    }
    Task<SpinData?> Draw() => Engine.Get(list is null ? $"spin?from={from}&kind={kind}&genre={Uri.EscapeDataString(genre)}&mood={mood}" : "spin?list=" + Uri.EscapeDataString(list), Wire.Default.SpinData);
    /// Another choice above the reel: what is in the draw now, at rest.
    async Task Fill()
    {
        var me = ++turn; won = null; busy = false; var d = await (next = Draw()); if (me != turn) return; if (genre != "" && d is { Error: null } && d.Genres.All(g => g.Value != genre)) { genre = ""; await Fill(); return; }        // the kind you chose has none of that genre
        now = d; next = Task.FromResult(d); Say(d); if (d is not null && list is null) Fill(d.Genres); if (asleep) return;
        if (d is { Tiles.Count: > 0 }) { reel.Visibility = Visibility.Visible; reel.Show(d.Tiles, d.Shape == "square"); _ = Backdrop(null, me); } else Look.Show(reel, false);
        if (list is not null) { title.Text = "Pick one for me"; tools.Children.Clear(); tools.Children.Add(new TextBlock { Text = d is { Count: > 0 } ? $"From the list you came from, {d.Count:N0} titles" : "", Style = Look.Of("Soft"), Height = 20 }); if (d is { Count: > 0 }) _ = Spin(); }
    }
    /// What stands under the reel while nothing has been picked.
    void Say(SpinData? d)
    {
        name.Text = d is null ? "" : d.Count == 0 ? "Nothing to draw from" : d.Count == 1 ? "One title is in the draw" : $"{d.Count:N0} titles are in the draw"; Look.Put(meta, d is null && next is { IsCompleted: true } ? "The app's engine did not answer. Try again." : d?.Empty ?? (d is { Count: > 0 } ? "Let one of them find you." : null)); Look.Put(why, null);
        go.Content = "Shuffle"; go.IsHitTestVisible = true; if (d is { Count: 0 } && go.FocusState != FocusState.Unfocused) tools.Children.OfType<ComboBox>().FirstOrDefault()?.Focus(FocusState.Programmatic); go.IsEnabled = d is { Count: > 0 }; foreach (var b in new[] { more, add, no }) Look.Show(b, false);
    }
    public async Task Spin()
    {
        if (busy || asleep) return; busy = true; var me = ++turn; if (scroll.VerticalOffset > 1) scroll.ChangeView(null, 0, null);
        go.IsHitTestVisible = false; if (Look.Motion) about.Opacity = 0; var d = await (next ??= Draw()); if (me != turn) return; next = null; if (d is not { Pick: { } pick }) { about.Opacity = 1; now = d; Say(d); busy = false; go.IsHitTestVisible = true; return; }
        now = d; won = null; foreach (var b in new[] { more, add, no }) Look.Show(b, false); if (!await reel.Run(d.Tiles, d.At, d.Shape == "square")) { if (me == turn) { about.Opacity = 1; busy = false; go.IsHitTestVisible = true; } return; }
        if (me != turn) return; won = pick; busy = false; name.Text = pick.Title; Look.Put(meta, pick.Meta); Look.Put(why, pick.Why); go.Content = "Shuffle again"; go.IsHitTestVisible = true; Label(); about.Opacity = 1; Motion.Enter(about, 0, 16, 0, 360); foreach (var b in acts.Children) if (b.Visibility == Visibility.Visible && b != go) Motion.FadeIn(b, 240);
        _ = Backdrop(pick, me); next = Draw(); if (await next is { Pick: { } then } ready && me == turn) foreach (var t in ready.Tiles.Skip(ready.At - 3).Take(6).Append(then)) { if (me != turn) return; await Art.File_(t.Cover, () => me == turn); }       // the next draw is ready before you ask for it
    }
    async Task Backdrop(Tile? of, int me)
    {
        var t = of ?? reel.Now; if (t is null) return; var small = await Art.File_(reel.Now?.Cover ?? t.Cover, () => me == turn); if (me != turn) return; Paint(await Art.Tint(small));
        var pic = of is null ? await Art.Load(t.Cover, 16, () => me == turn) : await Art.Load(of.Back ?? of.Wide, 1100, () => me == turn, Math.Clamp(ActualHeight, 0, 720)) ?? await Art.Load(t.Cover, 16, () => me == turn); if (me != turn || asleep) return; scene.ImageSource = pic; scene.Opacity = of is null ? 0.7 : 0.95; Motion.FadeIn(back, 700);
    }

    /* ---- what can be done with it */
    void Open() { if (won is { } t) MainWindow.Now.Page(t, reel.Cover); }
    void Label()
    {
        if (won is not { } t) return; var added = t.AddedUid is not null; Look.Show(more, true); Look.Show(add, t.Act == "plan" || added); Look.Show(no, t.Act == "plan" && !added); add.IsEnabled = !added;
        add.Content = (t.Kind, added) switch { ("game", true) => "On your wishlist", ("game", _) => "Add to wishlist", ("music", true) => "Saved", ("music", _) => "Save it", (_, true) => "On your plan", _ => "Add to plan" };
    }
    async void Add()
    {
        if (won is not { } t || t.AddedUid is not null) return; t.AddedUid = ""; Label();
        if (await Engine.Post("do", new Ask { Op = "add", Key = t.Key }) is { Ok: true } a) { (t.AddedUid, t.Id) = (a.Uid ?? "", a.Id); MainWindow.Now.Added(a, t.Title, t.Kind, null, t.Key, () => { (t.AddedUid, t.Id) = (null, null); if (won == t) Label(); }, this); }
        else { t.AddedUid = null; if (won == t) Label(); MainWindow.Now.Say("That did not work. Try again."); }
    }
    async void No() { if (won is not { Key: { } key } t || busy) return; next = null; await MainWindow.Now.Never(key, t.Title); if (won == t) await Spin(); }

    /* ---- the three games */
    /// The name of a game beside the title: everything there is to do stands in the first line, and the largest word is where you are.
    static Button Word(Button card)
    {
        var text = AutomationProperties.GetName(card); var b = new Button { Style = Look.Of("Link"), Content = new TextBlock { Text = text, FontFamily = Look.Poster, FontSize = 30, FontWeight = Microsoft.UI.Text.FontWeights.Normal }, Padding = new(10, 0, 10, 0), Margin = new(-10, 0, -10, 9), MinHeight = 0, CornerRadius = new(10), Opacity = 0.74, VerticalAlignment = VerticalAlignment.Bottom };
        b.OpacityTransition = new() { Duration = TimeSpan.FromMilliseconds(140) }; b.PointerEntered += (_, _) => b.Opacity = 1; b.PointerExited += (_, _) => b.Opacity = 0.74; b.GotFocus += (_, _) => { if (b.FocusState == FocusState.Keyboard) b.Opacity = 1; }; b.LostFocus += (_, _) => b.Opacity = 0.74;
        AutomationProperties.SetName(b, $"Play {text}"); b.Click += (_, _) => ((Microsoft.UI.Xaml.Automation.Provider.IInvokeProvider)new Microsoft.UI.Xaml.Automation.Peers.ButtonAutomationPeer(card)).Invoke(); return b;
    }
    void Games(FunData d)
    {
        cards.Children.Clear(); var n = 0; static Color On(byte a) => Prefs.Light ? Color.FromArgb(a, 233, 233, 240) : Color.FromArgb(a, 22, 22, 28);
        void Card(string head, string line, int best, double takes, Action open, Action<Grid> paint)
        {
            var art = new Grid { HorizontalAlignment = HorizontalAlignment.Stretch }; paint(art);
            var words = new StackPanel { VerticalAlignment = VerticalAlignment.Bottom, HorizontalAlignment = HorizontalAlignment.Left, Margin = new(22, 0, 22, 20), Children = { new TextBlock { Text = head, FontFamily = Look.Poster, FontSize = 32 }, new TextBlock { Text = line, FontSize = 13.5, Opacity = 0.84, FontWeight = Microsoft.UI.Text.FontWeights.Normal, TextWrapping = TextWrapping.Wrap, HorizontalAlignment = HorizontalAlignment.Left } } };
            if (best > 0) words.Children.Add(new TextBlock { Text = $"Your best: {best} of 50", FontSize = 13.5, Margin = new(0, 6, 0, 0) });
            var veil = new Microsoft.UI.Xaml.Shapes.Rectangle { Fill = new LinearGradientBrush { StartPoint = new(0, 0.6), EndPoint = new(1, 0.4), GradientStops = { new() { Color = On(0xF2), Offset = 0.1 }, new() { Color = On((byte)(Prefs.Light ? 0xCC : 0xA0)), Offset = 0.55 }, new() { Color = On((byte)(Prefs.Light ? 0x50 : 0x10)), Offset = 1 } } } };
            var b = new Button { Style = Look.Of("Pane"), Height = 188, Padding = new(0), CornerRadius = new(14), Background = new SolidColorBrush(On(255)), HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Stretch, VerticalContentAlignment = VerticalAlignment.Stretch, Content = new Grid { Children = { art, veil, words } } };
            // The words get what the pictures leave. On a small card the pictures step back behind them.
            b.SizeChanged += (_, e) => { var free = e.NewSize.Width - takes - 34; art.Opacity = takes > 0 && free < 150 ? 0.28 : 1; words.MaxWidth = (free < 150 ? e.NewSize.Width - 44 : free) + 44; }; AutomationProperties.SetName(b, head); b.Click += (_, _) => open(); Look.Press(b); Grid.SetColumn(b, n++); cards.Children.Add(b);
        }
        static async void Paint(Image i, string? url, int width, double tall = 0) { i.Source = await Art.Load(url, width, null, tall); Motion.FadeIn(i); }
        if (d.Duel.Count > 0) Card("This or that", "Sixteen titles, one winner", 0, 206, () => MainWindow.Now.Play(() => new DuelView(d.Duel)), g =>
        {
            for (var i = 0; i < d.Two.Count; i++)
            {
                var img = new Image { Stretch = Stretch.UniformToFill }; Paint(img, d.Two[i], 130, 170);
                g.Children.Add(new Grid { Width = 104, Height = 156, CornerRadius = new(8), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center, Margin = new(0, i == 0 ? 0 : 22, i == 0 ? 92 : 18, 0), RenderTransformOrigin = new(0.5, 0.5), RenderTransform = new RotateTransform { Angle = i == 0 ? -7 : 6 }, Children = { img } });
            }
        });
        if (d.Guess.Count > 0) Card("Guess it", "Name it from a scene, sharper each time you ask", d.Best, 0, () => MainWindow.Now.Play(() => new QuizView(false, d.Guess)), g => { var i = new Image { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }; Paint(i, d.Scene, 26); g.Children.Add(i); });
        if (d.Songs) Card("Guess the song", "One second first. Hear more when you need it", d.BestSong, 184, () => MainWindow.Now.Play(() => new QuizView(true, [])), g =>
        {
            var disc = new Grid { Width = 190, Height = 190, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 0, -34, 0) }; Look.Record(disc, 190, Prefs.Lamp.Color, On(255)); var img = new Image { Stretch = Stretch.UniformToFill }; Paint(img, d.Record, 140);
            g.Children.Add(disc); g.Children.Add(new Grid { Width = 124, Height = 124, CornerRadius = new(6), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 0, 60, 0), Children = { img } });
        });
        while (others.Children.Count > 1) others.Children.RemoveAt(1); foreach (var c in cards.Children.OfType<Button>()) others.Children.Add(Word(c));
        Look.Show(games, n > 0); for (var i = 0; i < 3; i++) cards.ColumnDefinitions[i].Width = i < n ? new(1, GridUnitType.Star) : new(0); if (n < 3) cards.ColumnSpacing = n > 1 ? 16 : 0;
        if (IsLoaded) Motion.Cascade(cards.Children, 0, 20, 60); Merge.Rows(lines, d.Winners.Count > 0 ? [new Row { Title = "Your winners", Hint = "from This or that", Shape = d.Winners.All(t => t.Kind == "music") ? "square" : "tall", Tiles = d.Winners }.Ready()] : []);
    }

#if DEBUG
    internal (Tile? Won, Tile? Shown, bool Busy, int Count) Peek => (won, reel.Now, busy, now?.Count ?? 0);
#endif
    public bool Key(VirtualKey k) { if (k == VirtualKey.Space && Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(XamlRoot) is not (Button or RadioButton or ComboBox)) { _ = Spin(); return true; } return false; }
    public async Task Fresh() { if (list is null && await Engine.Get("fun", Wire.Default.FunData) is { Error: null } d) { data = d; if (!asleep) Games(d); } }
    public void Land() => go.Focus(FocusState.Programmatic);
    public void Sleep() { if (asleep) return; asleep = true; turn++; wasAt = scroll.VerticalOffset; reel.Sleep(); scene.ImageSource = null; cards.Children.Clear(); rows.ItemsSource = null; busy = false; }
    public void Wake()
    {
        if (!asleep) return; asleep = false; about.Opacity = 1; rows.ItemsSource = lines; if (data is { } d) Games(d); UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); reel.Wake(); if (won is not null) { go.IsHitTestVisible = true; _ = Backdrop(won, turn); } else { Say(now); _ = Backdrop(null, turn); }
    }
}
