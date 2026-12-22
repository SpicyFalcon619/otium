using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// What every screen can do for the window around it.
public interface IScreen
{
    Color Ground { get; }                               // the colour the bar takes once the page is scrolled
    double Down { get; }                                // how far it is scrolled
    event Action? Moved;
    void Sleep();                                       // let go of pictures
    void Wake();
    void Land();                                        // put the keyboard somewhere sensible
}

/// One section: the big picture, the shortcuts, then row after row. All of it scrolls as one page.
public sealed partial class SectionView : UserControl, IScreen
{
    readonly string mode;
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly Hero hero = new();
    readonly StackPanel shortcuts = new() { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new(56, 6, 56, 26) };
    readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5 };
    readonly TextBlock message = new() { FontSize = 17, TextWrapping = TextWrapping.Wrap, MaxWidth = 520, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, TextAlignment = TextAlignment.Center };
    readonly Grid root = new();
    Section? data; List<Tile> features = []; Tile? shown; bool asleep; double wasAt;
    Button main = null!, info = null!, other = null!, hear = null!;
    public Color Ground => hero.Ground;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public SectionView(string mode)
    {
        this.mode = mode;
        var page = new StackPanel(); page.Children.Add(hero); page.Children.Add(new ScrollViewer { Content = shortcuts, HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false }); page.Children.Add(rows); page.Children.Add(new Border { Height = 40 });
        scroll.Content = page; root.Children.Add(scroll); root.Children.Add(message); Content = root;
        scroll.ViewChanged += (_, _) => Moved?.Invoke();
        SizeChanged += (_, e) => hero.Fit(e.NewSize.Height);
        hero.Painted += () => { root.Background = new SolidColorBrush(hero.Ground); Moved?.Invoke(); };
        hero.Buttons.Add(main = Look.Button("", "Act", Main)); hero.Lead = main;
        hero.Buttons.Add(info = Look.Button("More about it", "Act", () => { if (shown is { } t) MainWindow.Now.Page(t); }));
        hero.Buttons.Add(hear = Look.Button("Hear 30 seconds", "Act", () => Sound.Toggle(shown?.Hear)));
        hero.Buttons.Add(other = Look.Button("Not for me", "Act", Other));
        hero.Visibility = Visibility.Collapsed; Loaded += (_, _) => { hero.Follow(scroll); Sound.Changed += Label; turn.Start(); }; Unloaded += (_, _) => { Sound.Changed -= Label; turn.Stop(); };
        turn.Tick += (_, _) => Turn(); hero.PointerEntered += (_, _) => rest = true; hero.PointerExited += (_, _) => { rest = false; since = Environment.TickCount64; };
        _ = Load();
    }
    // Left alone at the top of the page, the big picture moves on by itself. Not while a hand or the keyboard is on it.
    readonly DispatcherTimer turn = new() { Interval = TimeSpan.FromSeconds(1) }; bool rest; long since = Environment.TickCount64;
    void Turn()
    {
        if (!Look.Motion || asleep || rest || busy || features.Count < 2 || scroll.VerticalOffset > 40 || Visibility != Visibility.Visible || !MainWindow.Now.Calm || Sound.Now is not null || Environment.TickCount64 - since < 12000 || shown?.AddedUid is not null) { if (scroll.VerticalOffset > 40 || !MainWindow.Now.Calm) since = Environment.TickCount64; return; }
        _ = Feature(features[(features.IndexOf(shown!) + 1) % features.Count]);
    }

    public async Task Load(bool quiet = false)
    {
        if (!quiet) message.Text = "";
        var got = await Engine.Get("shelves?mode=" + mode, Wire.Default.Section);
        if (got is null) { message.Text = "Your library could not be read. Close the app and open it again."; return; }
        foreach (var r in got.Rows) r.Ready();
        data = got; features = got.Features;
        shortcuts.Children.Clear();
        foreach (var c in got.Counts) { var b = Look.Button(c.N > 0 ? $"{c.Label}  {c.N:N0}" : c.Label, "Small", () => MainWindow.Now.List(c.More)); shortcuts.Children.Add(b); }
        Look.Show(shortcuts, got.Counts.Count > 0);
        if (asleep) return;
        rows.ItemsSource = got.Rows;
        hero.Visibility = features.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        message.Text = got.Rows.Count > 0 ? "" : got.Building ? "Finding things you might like. The first time takes about a minute." : "Nothing here yet. Connect an account from your profile, or use the search to add something.";
        if (features.Count > 0) { hero.Thumbs(features.Count > 1 ? features : null); await Feature(features[0], quiet); }
        if (got.Building && got.Rows.Count < 4) { await Task.Delay(5000); if (!asleep && IsLoaded) await Load(true); }
    }

    /// A small picture at the bottom right was chosen: it becomes the big one.
    public bool Pick(Tile t) { if (!features.Contains(t) || t.Shape != "thumb") return false; _ = Feature(t); return true; }
    async Task Feature(Tile t, bool calm = false)
    {
        if (shown is not null) shown.Chosen = false;
        shown = t; since = Environment.TickCount64; Sound.Stop(); Label(); await hero.Show(t, calm);
        foreach (var f in features) f.Chosen = f == t;
        foreach (var f in features.SkipWhile(f => f != t).Skip(1).Take(2)) await Art.File_(f.Back);       // the next two go to disk, not to memory
    }
    void Label()
    {
        if (shown is not { } t) return;
        main.Content = t.AddedUid is not null ? (t.Kind == "music" ? "Saved" : t.Kind == "game" ? "On your wishlist" : "On your plan") : t.Act switch { "step" => t.Kind is "manga" or "book" ? $"I read chapter {t.Next}" : $"I watched episode {t.Next}", "plan" => t.Kind == "music" ? "Save it" : t.Kind == "game" ? "Add to wishlist" : "Add to plan", _ => "Open" };
        main.IsEnabled = t.AddedUid is null;
        other.Content = t.AddedUid is not null ? "Undo" : "Not for me"; Look.Show(other, t.Act == "plan"); Look.Show(hear, t.Hear is not null); hear.Content = t.Hear is not null && Sound.Now == t.Hear ? "Stop" : "Hear 30 seconds";
    }
    bool busy;
    async void Main()
    {
        if (shown is not { } t || busy) return;
        busy = true;
        if (t.Act == "step") { var a = await Engine.Post("do", new Ask { Op = "step", Id = t.Id }); if (a is { Ok: true }) { MainWindow.Now.Say(a.Finished ? $"Finished {t.Title}" : $"Counted. {t.Title}, episode {t.Next}"); await Load(true); } }
        else if (t.Act == "plan" && await Engine.Post("do", new Ask { Op = "add", Key = t.Key }) is { Ok: true } a) { t.AddedUid = a.Uid ?? ""; t.Id = a.Id; Label(); await MainWindow.Now.Added(a, t.Title, t.Kind); }
        else if (t.Act is not ("step" or "plan")) MainWindow.Now.Page(t);
        busy = false;
    }
    async void Other()
    {
        if (shown is not { Key: { } key } t || busy) return;
        busy = true;
        if (t.AddedUid is not null) { await Engine.Post("do", new Ask { Op = "undo", Key = key, Uid = t.AddedUid }); t.AddedUid = null; t.Id = null; Label(); }
        else
        {
            await Engine.Post("do", new Ask { Op = "no", Key = key });
            var i = features.IndexOf(t); features = [.. features.Where(f => f != t)];
            hero.Thumbs(features.Count > 1 ? features : null);
            if (features.Count > 0) await Feature(features[Math.Min(i, features.Count - 1)]); else await Load(true);
        }
        busy = false;
    }

    public void Land() { if (hero.Visibility == Visibility.Visible && scroll.VerticalOffset < 1) main.Focus(FocusState.Programmatic); }
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; Sound.Stop(); hero.Sleep(); rows.ItemsSource = null; }
    public async void Wake()
    {
        if (!asleep) return;
        asleep = false; if (data is null) { await Load(); return; }
        rows.ItemsSource = data.Rows; UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); await hero.Wake(features.Count > 1 ? features : null);
        if (shown is not null) shown.Chosen = true;
    }
}

/// Everything behind "See all": filters on top, then as many covers as there are. More arrive as you scroll.
public sealed partial class ListView_ : UserControl, IScreen
{
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly TextBlock title = new() { FontFamily = Look.Poster, FontSize = 54 }, hint = new() { FontSize = 14, Opacity = 0.66, VerticalAlignment = VerticalAlignment.Bottom, Margin = new(14, 0, 0, 12) }, message = new() { FontSize = 16, Margin = new(56, 24, 56, 40), Opacity = 0.8, TextWrapping = TextWrapping.Wrap };
    readonly StackPanel filters = new() { Orientation = Orientation.Horizontal, Spacing = 10, Margin = new(56, 14, 56, 26) };
    readonly ItemsRepeater grid = new() { ItemTemplate = Look.TileT, Margin = new(56, 0, 56, 0), VerticalCacheLength = 0.5 };
    readonly TextBox find = new() { Style = Look.Of("Field"), PlaceholderText = "Find in this list", Width = 240 };
    readonly System.Collections.ObjectModel.ObservableCollection<Tile> tiles = [];
    readonly Dictionary<string, string> ask = [];
    int page = 1, turn; bool more, loading, asleep, built, landed; double wasAt;
    readonly DispatcherTimer typing = new() { Interval = TimeSpan.FromMilliseconds(300) };
    public Color Ground => Color.FromArgb(255, 14, 14, 18);
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public ListView_(string query)
    {
        foreach (var part in query.Split('&')) { var kv = part.Split('=', 2); ask[kv[0]] = Uri.UnescapeDataString((kv.Length > 1 ? kv[1] : "").Replace('+', ' ')); }
        var head = new StackPanel { Orientation = Orientation.Horizontal, Margin = new(56, 62, 56, 0) }; head.Children.Add(title); head.Children.Add(hint);
        var all = new StackPanel(); all.Children.Add(head); all.Children.Add(filters); all.Children.Add(grid); all.Children.Add(message);
        scroll.Content = all; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } };
        grid.ElementPrepared += Look.Ready; grid.ElementClearing += Look.Gone; grid.ItemsSource = tiles;
        scroll.ViewChanged += (_, _) => { Moved?.Invoke(); if (more && !loading && scroll.VerticalOffset + scroll.ViewportHeight * 2.2 > scroll.ExtentHeight) _ = Next(); };
        typing.Tick += (_, _) => { typing.Stop(); if (ask.GetValueOrDefault("q", "") != find.Text) { ask["q"] = find.Text; _ = Again(); } };
        find.TextChanged += (_, _) => { typing.Stop(); typing.Start(); };
        _ = Again();
    }
    async Task Again() { page = 1; turn++; more = loading = false; await Next(); }
    async Task Next()
    {
        loading = true; var me = turn;
        if (page == 1 && tiles.Count == 0) message.Text = "Getting the list";
        var q = string.Join('&', ask.Where(a => a.Value != "").Select(a => a.Key + "=" + Uri.EscapeDataString(a.Value)));
        var got = await Engine.Get($"list?{q}&page={page}", Wire.Default.ListData);
        if (me != turn) return;
        loading = false;
        if (got is null || got.Error is not null) { more = false; message.Text = tiles.Count > 0 ? "The rest did not arrive. Scroll up and down to try again." : "This list could not be read just now. Check your connection and try again."; if (tiles.Count > 0) more = true; return; }
        if (page == 1)
        {
            title.Text = got.Title; tiles.Clear();
            grid.Layout = new UniformGridLayout { MinItemWidth = Tile.Broad(got.Shape), MinItemHeight = Tile.Tall(got.Shape) + 50, MinColumnSpacing = 18, MinRowSpacing = 18, ItemsJustification = UniformGridLayoutItemsJustification.SpaceBetween };
            if (!built) { built = true; Filters(got); }
        }
        hint.Text = got.Hint;
        var seen = tiles.Select(t => t.Id ?? t.Key).ToHashSet();
        foreach (var t in got.Tiles) if (seen.Add(t.Id ?? t.Key)) { t.Shape = got.Shape; tiles.Add(t); }
        more = got.More; page++;
        message.Text = tiles.Count > 0 ? "" : "Nothing here with these filters.";
        if (!landed) { landed = true; DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => { if (!asleep && scroll.VerticalOffset < 1) Land(); }); }
        if (more && got.Tiles.Count < 30) await Next();
    }
    void Filters(ListData d)
    {
        filters.Children.Clear();
        foreach (var g in d.Groups)
        {
            var box = new ComboBox { Height = 42, CornerRadius = new(21), Padding = new(18, 0, 0, 0), FontSize = 14, MinWidth = 130, Background = new SolidColorBrush(Color.FromArgb(0x1F, 255, 255, 255)), BorderThickness = new(0) };
            Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(box, g.Title);
            foreach (var o in g.Options) box.Items.Add(new ComboBoxItem { Content = o.Label, Tag = o.Value });
            box.SelectedIndex = Math.Max(0, g.Options.FindIndex(o => o.Value == g.Value));
            box.SelectionChanged += (_, _) => { ask[g.Key] = (box.SelectedItem as ComboBoxItem)?.Tag as string ?? ""; scroll.ChangeView(null, 0, null, true); _ = Again(); };
            filters.Children.Add(box);
        }
        if (d.Search) filters.Children.Add(find);
    }
    public void Land() { if (tiles.FirstOrDefault()?.Holder is Control c) c.Focus(FocusState.Programmatic); }
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; grid.ItemsSource = null; }
    public void Wake() { if (!asleep) return; asleep = false; grid.ItemsSource = tiles; UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); }
}

/// One box that looks in your library and in every catalogue. The first answers show at once, the rest join as they come.
public sealed partial class SearchView : UserControl, IScreen
{
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly TextBox box = new() { Style = Look.Of("Field"), Height = 60, FontSize = 24, CornerRadius = new(30), Padding = new(28, 13, 20, 12), PlaceholderText = "Search films, series, anime, games, manga, books, music and people" };
    readonly StackPanel kinds = new() { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new(56, 14, 56, 26) };
    readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5 };
    readonly TextBlock message = new() { FontSize = 16, Opacity = 0.78, Margin = new(58, 6, 56, 40), TextWrapping = TextWrapping.Wrap };
    readonly DispatcherTimer typing = new() { Interval = TimeSpan.FromMilliseconds(380) };
    readonly BestCard best = new() { Margin = new(56, 0, 56, 30) };
    string kind = ""; int turn; bool asleep; double wasAt; List<Row> got = [];
    public Color Ground => Color.FromArgb(255, 14, 14, 18);
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public SearchView(string text)
    {
        var all = new StackPanel(); all.Children.Add(new Border { Child = box, Margin = new(56, 72, 56, 0), MaxWidth = 900, HorizontalAlignment = HorizontalAlignment.Stretch }); all.Children.Add(kinds); all.Children.Add(best); all.Children.Add(rows); all.Children.Add(message); rows.ElementPrepared += Look.RowReady;
        scroll.Content = all; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } };
        ((Border)all.Children[0]).HorizontalAlignment = HorizontalAlignment.Left; ((Border)all.Children[0]).Width = 900;
        SizeChanged += (_, e) => ((Border)all.Children[0]).Width = Math.Min(900, e.NewSize.Width - 112);
        scroll.ViewChanged += (_, _) => Moved?.Invoke();
        foreach (var (k, l) in new[] { ("", "Everything"), ("movie", "Movies"), ("tv", "TV"), ("anime", "Anime"), ("game", "Games"), ("manga", "Manga"), ("book", "Books"), ("music", "Music"), ("person", "People") })
        {
            var b = new RadioButton { Content = l, Style = Look.Of("Pill"), GroupName = "searchkind", IsChecked = k == "" };
            b.Checked += (_, _) => { if (kind != k) { kind = k; _ = Go(); } }; kinds.Children.Add(b);
        }
        Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(box, "Name to search");
        typing.Tick += (_, _) => { typing.Stop(); _ = Go(); };
        box.TextChanged += (_, _) => { typing.Stop(); typing.Start(); };
        box.KeyDown += (_, e) => { if (e.Key == Windows.System.VirtualKey.Enter) { typing.Stop(); _ = Go(); } };
        if (text != "") box.Text = text; else _ = Go();
    }
    async Task Go()
    {
        var text = box.Text.Trim(); var me = ++turn;
        if (text.Length < 2)
        {
            message.Text = ""; best.Show(null); var all = await Engine.Get("find?q=&kind=" + kind, Wire.Default.SearchData);
            if (me != turn || all is null) return;
            foreach (var r in all.Rows) r.Ready(); got = all.Rows; if (!asleep) rows.ItemsSource = got; return;
        }
        message.Text = "Looking everywhere";
        for (var n = 0; n < 14; n++)
        {
            var d = await Engine.Get($"find?q={Uri.EscapeDataString(text)}&kind={kind}&wait={(n == 0 ? "1" : "3")}", Wire.Default.SearchData);
            if (me != turn) return;
            if (d is null || d.Error is not null) { message.Text = "The search did not work just now. Check your connection and try again."; return; }
            var stamp = string.Join('|', d.Rows.Select(r => r.Title + r.Tiles.Count));
            if (stamp != string.Join('|', got.Select(r => r.Title + r.Tiles.Count)) || n == 0) { foreach (var r in d.Rows) { r.Ready(); r.Shown = n > 0 && got.Any(g => g.Title == r.Title); foreach (var t in r.Tiles) t.Shown = r.Shown; } got = d.Rows; if (!asleep) rows.ItemsSource = got; }
            best.Show(d.Best);
            if (!d.More) { message.Text = got.Count == 0 ? $"Nothing found for \u201C{text}\u201D. Check the spelling, or try fewer words." : d.Missing.Count > 0 ? "No answer this time for: " + string.Join(", ", d.Missing) + "." : ""; return; }
            message.Text = "Still looking in the other catalogues";
        }
        message.Text = "";
    }
    public void Land() => box.Focus(FocusState.Programmatic);
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; rows.ItemsSource = null; best.Sleep(); }
    public void Wake() { if (!asleep) return; asleep = false; rows.ItemsSource = got; best.Wake(); UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); }
}

/// The one title you most likely mean, large.
public sealed partial class BestCard : UserControl
{
    readonly Grid card = new() { Height = 236, HorizontalAlignment = HorizontalAlignment.Left, CornerRadius = new(16), Background = Look.Ink(0x14) };
    readonly Image back = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }, cover = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly TextBlock name = new() { FontFamily = Look.Poster, FontSize = 44, LineHeight = 44, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, MaxLines = 1, TextTrimming = TextTrimming.CharacterEllipsis }, meta = new() { FontSize = 14.5, Opacity = 0.84, Margin = new(0, 4, 0, 0) }, text = new() { FontSize = 14, LineHeight = 21, Opacity = 0.84, MaxLines = 2, TextWrapping = TextWrapping.Wrap, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new(0, 8, 0, 0) };
    readonly StackPanel acts = new() { Orientation = Orientation.Horizontal, Spacing = 10, Margin = new(0, 14, 0, 0) }; readonly Border frame; Tile? t; int turn;
    public BestCard()
    {
        Visibility = Visibility.Collapsed; card.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); card.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) });
        var pic = new Grid { Children = { back, new Microsoft.UI.Xaml.Shapes.Rectangle { Fill = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(1, 0), GradientStops = { new() { Color = Color.FromArgb(0xF2, 14, 14, 18), Offset = 0 }, new() { Color = Color.FromArgb(0xC8, 14, 14, 18), Offset = 0.5 }, new() { Color = Color.FromArgb(0x30, 14, 14, 18), Offset = 1 } } } } } };
        Grid.SetColumnSpan(pic, 2); card.Children.Add(pic); frame = new Border { Width = 132, Height = 198, CornerRadius = new(8), Margin = new(19), Background = Look.Ink(0x1C), Child = cover }; card.Children.Add(frame);
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new(6, 0, 28, 0), MaxWidth = 640, HorizontalAlignment = HorizontalAlignment.Left, Children = { name, meta, text, acts } }; Grid.SetColumn(words, 1); card.Children.Add(words);
        SizeChanged += (_, e) => card.Width = Math.Min(1180, e.NewSize.Width);
        card.Tapped += (_, e) => { if (t is not null && Motion.Up<Button>(e.OriginalSource as DependencyObject) is null) MainWindow.Now.Page(t, cover); }; Content = card;
    }
    public async void Show(Tile? n)
    {
        if (n is not null && t is not null && (n.Key ?? n.Id) == (t.Key ?? t.Id) && n.Mine == t.Mine) return;
        var me = ++turn; var was = t; t = n; Look.Show(this, n is not null); if (n is null) { Sleep(); return; }
        name.Text = n.Title; Look.Put(meta, n.Meta); Look.Put(text, n.Blurb); acts.Children.Clear(); acts.Children.Add(Look.Button("Open", "Act", () => MainWindow.Now.Page(n, cover)));
        if (!n.Mine && n.Key is not null && n.Kind is not ("person" or "album")) { Button b = null!; b = Look.Button(n.Kind switch { "game" => "Add to wishlist", "music" => "Save it", _ => "Add to plan" }, "Act", async () => { b.IsEnabled = false; if (await Engine.Post("do", new Ask { Op = "add", Key = n.Key }) is { Ok: true } a) { n.Mine = true; n.Id = a.Id; b.Content = n.Kind switch { "game" => "On your wishlist", "music" => "Saved", _ => "On your plan" }; await MainWindow.Now.Added(a, n.Title, n.Kind, null, n.Key); } else { b.IsEnabled = true; MainWindow.Now.Say("That did not work. Try again."); } }); acts.Children.Add(b); }
        var square = n.Kind is "music" or "album" or "person"; frame.Width = square ? 198 : 132; frame.CornerRadius = new(n.Kind == "person" ? 99 : 8);
        if (was is null) Motion.Enter(this, 0, 24);
        await Paint(n, me);
    }
    async Task Paint(Tile n, int me)
    {
        cover.Source = back.Source = null; var c = await Art.Load(n.Poster ?? n.Wide, (int)frame.Width); if (me != turn) return; cover.Source = c; n.Picture = c; Motion.FadeIn(cover);
        var b = await ((n.Back ?? n.Wide) is { } wide ? Art.Load(wide, 900) : Art.Load(n.Poster, 14)); if (me != turn || b is null) return; back.Source = b; Motion.FadeIn(back, 420);
    }
    public void Sleep() { turn++; cover.Source = back.Source = null; if (t is not null) t.Picture = null; }
    public void Wake() { if (t is { } n) _ = Paint(n, ++turn); }
}

/// Thirty seconds of a song. One at a time; whoever shows a play button is told when that changes.
public static class Sound
{
    static Windows.Media.Playback.MediaPlayer? player; static int turn;
    public static string? Now { get; private set; }
    public static event Action? Changed;
    public static async void Toggle(string? id)
    {
        var same = id == Now; Stop(); if (id is null || same) return;
        var me = ++turn; Now = id; Changed?.Invoke();
        var url = (await Engine.Get("preview?id=" + Uri.EscapeDataString(id), Wire.Default.UrlAnswer))?.Url;
        if (me != turn) return;
        if (url is null) { Stop(); MainWindow.Now.Say("There is no preview of this song"); return; }
        var ui = MainWindow.Now.DispatcherQueue; player = new() { Source = Windows.Media.Core.MediaSource.CreateFromUri(new Uri(url)), Volume = 0.6 };
        player.MediaEnded += (_, _) => ui.TryEnqueue(() => { if (me == turn) Stop(); }); player.MediaFailed += (_, _) => ui.TryEnqueue(() => { if (me == turn) Stop(); }); player.Play();
    }
    public static void Stop() { turn++; player?.Dispose(); player = null; if (Now is null) return; Now = null; Changed?.Invoke(); }
}
