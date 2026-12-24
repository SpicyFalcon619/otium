using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// What every screen can do for the window around it.
public interface IScreen
{
    Color Ground { get; }                               // what the page stands on, and the colour the bar takes once it is scrolled
    bool Night => false;                                // a picture lies under the bar just now: its words are white, also in the light theme
    Color Scrim => Ground;                              // and this is the bar's colour for as long
    double Down { get; }                                // how far it is scrolled
    event Action? Moved;
    void Sleep();                                       // let go of pictures
    void Wake();
    void Land();                                        // put the keyboard somewhere sensible
    bool Key(Windows.System.VirtualKey k) => false;     // a key it wants for itself, before the arrows move about
    Task Fresh();                                       // something in your library changed: show it, and let everything else stay where it is
}

/// One section: the big picture, the shortcuts, then row after row. All of it scrolls as one page.
public sealed partial class SectionView : UserControl, IScreen
{
    readonly string mode;
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly Hero hero = new();
    readonly StackPanel shortcuts = new() { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new(56, 6, 56, 26) };
    readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5, Layout = new Shelving() };
    readonly TextBlock message = new() { FontSize = 17, TextWrapping = TextWrapping.Wrap, MaxWidth = 520, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, TextAlignment = TextAlignment.Center };
    readonly Grid root = new(); readonly StackPanel page = new();
    readonly System.Collections.ObjectModel.ObservableCollection<Row> lines = [];
    readonly Waiting wait = Waiting.Rows("wide", "tall", "tall"); readonly TextBlock first = new() { FontFamily = Look.Poster, FontSize = 54, LineHeight = 58, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap, Margin = new(56, 86, 56, 0), Visibility = Visibility.Collapsed }, firstMore = new() { Style = Look.Of("Soft"), FontSize = 15, Margin = new(56, 6, 56, 22), Visibility = Visibility.Collapsed };
    Section? data; List<Tile> features = []; Tile? shown; int asked; bool asleep; double wasAt;
    Button main = null!, info = null!, other = null!, hear = null!;
    public Color Ground => hero.Ground;
    public Color Scrim => hero.Scrim;
    public bool Night => features.Count > 0 && scroll.VerticalOffset < hero.ActualHeight - 56;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public SectionView(string mode)
    {
        this.mode = mode;
        page.Children.Add(hero); page.Children.Add(Look.Under()); page.Children.Add(first); page.Children.Add(firstMore); page.Children.Add(Look.Across(shortcuts)); page.Children.Add(rows); page.Children.Add(wait); page.Children.Add(new Border { Height = 40 });
        scroll.Content = page; root.Children.Add(scroll); root.Children.Add(message); Content = root;
        scroll.ViewChanged += (_, _) => Moved?.Invoke(); Look.Hold(scroll);
        SizeChanged += (_, e) => hero.Fit(e.NewSize.Height);
        hero.Painted += () => { root.Background = new SolidColorBrush(hero.Ground); Moved?.Invoke(); }; hero.SizeChanged += (_, _) => Moved?.Invoke();      // whether the bar stands on a picture is only known once that has a height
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
        if (!Look.Motion || !Prefs.Now.Turn || asleep || rest || busy || features.Count < 2 || scroll.VerticalOffset > 40 || Visibility != Visibility.Visible || !MainWindow.Now.Calm || Sound.Now is not null || Environment.TickCount64 - since < 12000 || shown?.AddedUid is not null) { if (scroll.VerticalOffset > 40 || !MainWindow.Now.Calm) since = Environment.TickCount64; return; }
        _ = Feature(features[(features.IndexOf(shown!) + 1) % features.Count]);
    }

    public async Task Load(bool quiet = false)
    {
        var me = ++asked; if (!quiet) message.Text = ""; if (data is null) { wait.Margin = new(0, 96, 0, 0); wait.Show(); }
        var got = await Engine.Get("shelves?mode=" + mode, Wire.Default.Section);
        if (me != asked) return;
        if (got is not { Error: null }) { wait.Done(); if (data is null) message.Text = "Your library could not be read. Close the app and open it again."; return; }
        foreach (var r in got.Rows) r.Ready();
        data = got; Merge.Rows(lines, got.Rows); var before = features;
        features = [.. got.Features.Select(n => { if (before.FirstOrDefault(f => Merge.Same(f, n)) is not { } was) return n; was.Take(n); return was; })];
        foreach (var f in before) if (f is { Mine: true, AddedUid: not null } or { AddedUid: not null, Act: "plan" } && !features.Contains(f)) features.Insert(Math.Min(before.IndexOf(f), features.Count), f);      // just added: it stays, with "Undo"
        if (shortcuts.Children.Count != got.Counts.Count) { shortcuts.Children.Clear(); for (var i = 0; i < got.Counts.Count; i++) { var n = i; shortcuts.Children.Add(Look.Button("", "Small", () => MainWindow.Now.List(data.Counts[n].More))); } }
        for (var i = 0; i < got.Counts.Count; i++) { var c = got.Counts[i]; ((Button)shortcuts.Children[i]).Content = c.N > 0 ? $"{c.Label}  {c.N:N0}" : c.Label; }
        Look.Show(shortcuts, got.Counts.Count > 0);
        if (asleep) return;
        if (rows.ItemsSource is null) rows.ItemsSource = lines;
        hero.Visibility = features.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        var early = got.Building && got.Rows.Count < 4 && features.Count == 0; Look.Put(first, early ? "Finding things you might like" : null); Look.Put(firstMore, early ? "The first time takes about a minute. Whatever is found shows up here by itself." : null);
        page.Padding = new(0, features.Count > 0 || early ? 0 : 84, 0, 0);          // nothing big at the top: the page begins below the bar
        if (got.Building && got.Rows.Count < 4) { wait.Margin = new(0, 0, 0, 0); wait.Show(); } else wait.Done();
        message.Text = got.Rows.Count > 0 || got.Building ? "" : "Nothing here yet. Connect an account in Settings, or use the search to add something.";
        if (features.Count > 0) { if (!features.SequenceEqual(before)) hero.Thumbs(features.Count > 1 ? features : null); await Feature(shown is not null && features.Contains(shown) ? shown : features[Math.Clamp(shown is null ? 0 : before.IndexOf(shown), 0, features.Count - 1)], quiet); }
        if (got.Building && got.Rows.Count < 4) { await Task.Delay(5000); if (!asleep && IsLoaded) await Load(true); }
    }

    /// A small picture at the bottom right was chosen: it becomes the big one.
    public bool Pick(Tile t) { if (!features.Contains(t) || t.Shape != "thumb") return false; _ = Feature(t); return true; }
    async Task Feature(Tile t, bool calm = false)
    {
        if (shown is not null) shown.Chosen = false;
        if (shown != t) Sound.Stop(); shown = t; since = Environment.TickCount64; Label(); await hero.Show(t, calm);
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
        if (t.Act == "step")
        {
            main.Content = "Counted"; Motion.Pop(main); var a = await Engine.Post("do", new Ask { Op = "step", Id = t.Id });
            if (a is { Ok: true }) { MainWindow.Now.Say(a.Finished ? $"Finished {t.Title}" : $"Counted. {t.Title}, {(t.Kind is "manga" or "book" ? "chapter" : "episode")} {t.Next}"); await Load(true); } else MainWindow.Now.Say(a?.Error ?? "That did not work. Try again.");
            Label();
        }
        else if (t.Act == "plan")
        {
            t.AddedUid = ""; Label(); var a = await Engine.Post("do", new Ask { Op = "add", Key = t.Key });
            if (a is { Ok: true }) { t.AddedUid = a.Uid ?? ""; t.Id = a.Id; MainWindow.Now.Added(a, t.Title, t.Kind); } else { t.AddedUid = null; Label(); MainWindow.Now.Say(a?.Error ?? "That did not work. Try again."); }
        }
        else MainWindow.Now.Page(t);
        busy = false;
    }
    async void Other()
    {
        if (shown is not { Key: { } key } t || busy) return;
        busy = true;
        if (t.AddedUid is { } uid) { (t.AddedUid, t.Id) = (null, null); t.Own(false); Label(); await Engine.Post("do", new Ask { Op = "undo", Key = key, Uid = uid }); MainWindow.Now.Changed(); }
        else
        {
            var i = features.IndexOf(t); features = [.. features.Where(f => f != t)];
            hero.Thumbs(features.Count > 1 ? features : null);
            if (features.Count > 0) _ = Feature(features[Math.Min(i, features.Count - 1)]);
            await MainWindow.Now.Never(key, t.Title);
        }
        busy = false;
    }

    public Task Fresh() => Load(true);
    public void Land() { if (hero.Visibility == Visibility.Visible && scroll.VerticalOffset < 1) main.Focus(FocusState.Programmatic); }
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; Sound.Stop(); hero.Sleep(); rows.ItemsSource = null; }
    public async void Wake()
    {
        if (!asleep) return;
        asleep = false; if (data is null) { await Load(); return; }
        rows.ItemsSource = lines; UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); await hero.Wake(features.Count > 1 ? features : null);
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
    readonly Button any = new() { Style = Look.Of("Act"), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Bottom, Margin = new(0, 0, 0, 6), Content = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { new FontIcon { Glyph = "\uE8B1", FontSize = 15 }, new TextBlock { Text = "Pick one for me" } } } };
    readonly System.Collections.ObjectModel.ObservableCollection<Tile> tiles = [];
    readonly Dictionary<string, string> ask = [];
    readonly Waiting wait = Waiting.Grid("tall"); int page = 1, turn; string shape = "tall"; bool more, loading, asleep, built, landed; double wasAt;
    readonly DispatcherTimer typing = new() { Interval = TimeSpan.FromMilliseconds(300) };
    public Color Ground => Prefs.Room;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public ListView_(string query)
    {
        foreach (var part in query.Split('&')) { var kv = part.Split('=', 2); ask[kv[0]] = Uri.UnescapeDataString((kv.Length > 1 ? kv[1] : "").Replace('+', ' ')); }
        var words = new StackPanel { Orientation = Orientation.Horizontal }; words.Children.Add(title); words.Children.Add(hint); var head = new Grid { Margin = new(56, 62, 56, 0), Children = { words, any } }; title.TextTrimming = TextTrimming.CharacterEllipsis;
        any.Click += (_, _) => MainWindow.Now.Pick(Words); Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(any, "Pick one for me"); Look.Press(any); Look.Show(any, false);
        var all = new StackPanel(); all.Children.Add(head); all.Children.Add(filters); all.Children.Add(new Grid { Children = { wait, grid } }); all.Children.Add(message);
        wait.Form(shape = ask.GetValueOrDefault("kind") == "music" ? "square" : "tall"); wait.Margin = grid.Margin; wait.Slow += () => hint.Text = "This takes longer than usual. It is still being asked."; grid.OpacityTransition = new() { Duration = TimeSpan.FromMilliseconds(220) };
        scroll.Content = all; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } };
        grid.ElementPrepared += Look.Ready; grid.ElementClearing += Look.Gone; grid.ItemsSource = tiles;
        scroll.ViewChanged += (_, _) => { Moved?.Invoke(); if (more && !loading && scroll.VerticalOffset + scroll.ViewportHeight * 2.2 > scroll.ExtentHeight) _ = Next(); };
        typing.Tick += (_, _) => { typing.Stop(); if (ask.GetValueOrDefault("q", "") != find.Text) { ask["q"] = find.Text; _ = Again(); } };
        find.TextChanged += (_, _) => { typing.Stop(); typing.Start(); };
        _ = Again();
    }
    async Task Again() { page = 1; turn++; more = loading = false; await Next(); }
    /// Which list this is and what it can be narrowed down to is known on this PC. That does not wait for a catalogue on the internet.
    async Task Early(int me)
    {
        var got = await Engine.Get($"list?{Words}&head=1", Wire.Default.ListData); if (me != turn || !loading || page > 1 || got is not { Error: null }) return;
        title.Text = got.Title; hint.Text = got.Hint; shape = got.Shape; wait.Form(shape); if (!built && got.Groups.Count > 0) { built = true; Filters(got); }
    }
    /// Another filter: the covers of the last one step back until the new ones are here.
    async Task Pale(int me) { await Task.Delay(200); if (me == turn && loading && page == 1) grid.Opacity = 0.35; }
    async Task Next()
    {
        loading = true; var me = turn;
        if (page > 1) message.Text = "Getting more"; else if (tiles.Count > 0) _ = Pale(me); else { message.Text = ""; wait.Show(); if (ask.GetValueOrDefault("src") == "all") _ = Early(me); else if (title.Text == "") hint.Text = "Getting the list"; }
        var got = await Engine.Get($"list?{Words}&page={page}", Wire.Default.ListData);
        if (me != turn) return;
        loading = false; wait.Done(); grid.Opacity = 1;
        if (got is null || got.Error is not null) { more = false; message.Text = tiles.Count > 0 ? "The rest did not arrive. Scroll up and down to try again." : "This list could not be read just now. Check your connection and try again."; if (tiles.Count > 0) more = true; else hint.Text = ""; return; }
        if (page == 1)
        {
            title.Text = got.Title; tiles.Clear();
            grid.Layout = new UniformGridLayout { MinItemWidth = Tile.Broad(got.Shape), MinItemHeight = Tile.Tall(got.Shape) + 50, MinColumnSpacing = 18, MinRowSpacing = 18, ItemsJustification = UniformGridLayoutItemsJustification.SpaceBetween };
            shape = got.Shape; if (!built) { built = true; Filters(got); }
        }
        hint.Text = got.Hint;
        var seen = tiles.Select(t => t.Id ?? t.Key).ToHashSet();
        foreach (var t in got.Tiles) if (seen.Add(t.Id ?? t.Key)) { t.Shape = got.Shape; tiles.Add(t); }
        more = got.More; page++;
        message.Text = tiles.Count > 0 ? "" : "Nothing here with these filters."; Look.Show(any, tiles.Count > 1);
        if (!landed) { landed = true; DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => { if (!asleep && scroll.VerticalOffset < 1) Land(); }); }
        if (more && got.Tiles.Count < 30) await Next();
    }
    string Words => string.Join('&', ask.Where(a => a.Value != "").Select(a => a.Key + "=" + Uri.EscapeDataString(a.Value)));
    /// As much of the list as is here is read again. What left it goes, what is new comes, and the rest keeps its place.
    public async Task Fresh()
    {
        if (page < 2) { await Again(); return; }
        var me = ++turn; var upto = page - 1; loading = true; var all = new List<Tile>(); ListData? got = null; var whole = ask.GetValueOrDefault("src") == "all";
        for (var n = 1; n <= (whole ? upto : 1); n++) { got = await Engine.Get($"list?{Words}&page={n}&pages={(whole ? 1 : upto)}", Wire.Default.ListData); if (me != turn) return; if (got is not { Error: null }) { loading = false; return; } all.AddRange(got.Tiles); }
        foreach (var t in all) t.Shape = shape; Merge.Tiles(tiles, [.. all.DistinctBy(t => t.Id ?? t.Key)]); more = got!.More; loading = false; hint.Text = got.Hint; message.Text = tiles.Count > 0 ? "" : "Nothing here with these filters.";
        for (var i = 0; i < got.Groups.Count && i < boxes.Count; i++) foreach (var o in got.Groups[i].Options) if (boxes[i].Items.OfType<ComboBoxItem>().FirstOrDefault(x => x.Tag as string == o.Value) is { } line) line.Content = o.Label; else boxes[i].Items.Add(new ComboBoxItem { Content = o.Label, Tag = o.Value });
    }
    readonly List<ComboBox> boxes = [];
    void Filters(ListData d)
    {
        filters.Children.Clear();
        foreach (var g in d.Groups)
        {
            var box = new ComboBox { Height = 42, CornerRadius = new(21), Padding = new(18, 0, 0, 0), FontSize = 14, MinWidth = 130, Background = Look.Ink(0x1F), BorderThickness = new(0) };
            Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(box, g.Title);
            foreach (var o in g.Options) box.Items.Add(new ComboBoxItem { Content = o.Label, Tag = o.Value });
            box.SelectedIndex = Math.Max(0, g.Options.FindIndex(o => o.Value == g.Value));
            box.SelectionChanged += (_, _) => { ask[g.Key] = (box.SelectedItem as ComboBoxItem)?.Tag as string ?? ""; scroll.ChangeView(null, 0, null, true); _ = Again(); };
            filters.Children.Add(box); boxes.Add(box);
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
    readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5, Layout = new Shelving() };
    readonly TextBlock message = new() { FontSize = 16, Opacity = 0.78, Margin = new(58, 6, 56, 40), TextWrapping = TextWrapping.Wrap };
    readonly DispatcherTimer typing = new() { Interval = TimeSpan.FromMilliseconds(380) };
    readonly Waiting wait = Waiting.Rows("tall", "tall");
    readonly BestCard best = new() { Margin = new(56, 0, 56, 30) };
    string kind = ""; int turn; bool asleep; double wasAt; System.Collections.ObjectModel.ObservableCollection<Row> got = [];
    public Color Ground => Prefs.Room;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public SearchView(string text)
    {
        var all = new StackPanel(); all.Children.Add(new Border { Child = box, Margin = new(56, 72, 56, 0), MaxWidth = 900, HorizontalAlignment = HorizontalAlignment.Stretch }); all.Children.Add(kinds); all.Children.Add(best); all.Children.Add(rows); all.Children.Add(message); all.Children.Add(wait); rows.ElementPrepared += Look.RowReady; rows.OpacityTransition = new() { Duration = TimeSpan.FromMilliseconds(220) };
        wait.Slow += () => { if (message.Text == "Looking everywhere") message.Text = "Looking everywhere. This takes longer than usual"; };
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
        box.Text = text; _ = Go();
    }
    async Task Go()
    {
        var text = box.Text.Trim(); var me = ++turn;
        if (text.Length < 2)
        {
            wait.Done(); rows.Opacity = 1; message.Text = ""; best.Show(null); var all = await Engine.Get("find?q=&kind=" + kind, Wire.Default.SearchData);
            if (me != turn || all is null) return;
            foreach (var r in all.Rows) r.Ready(); got = [.. all.Rows]; if (!asleep) rows.ItemsSource = got; return;
        }
        message.Text = "Looking everywhere"; if (got.Count == 0) wait.Show(); else _ = Pale(me);
        for (var n = 0; n < 14; n++)
        {
            var d = await Engine.Get($"find?q={Uri.EscapeDataString(text)}&kind={kind}&wait={(n == 0 ? "1" : "3")}", Wire.Default.SearchData);
            if (me != turn) return; rows.Opacity = 1; pale = false;
            if (d is null || d.Error is not null) { wait.Done(); message.Text = "The search did not work just now. Check your connection and try again."; return; }
            var stamp = string.Join('|', d.Rows.Select(r => r.Title + r.Tiles.Count));
            if (stamp != string.Join('|', got.Select(r => r.Title + r.Tiles.Count)) || n == 0) { foreach (var r in d.Rows) { r.Ready(); r.Shown = n > 0 && got.Any(g => g.Title == r.Title); foreach (var t in r.Tiles) t.Shown = r.Shown; } got = [.. d.Rows]; if (!asleep) rows.ItemsSource = got; }
            best.Show(d.Best); if (got.Count > 0 || !d.More) wait.Done(); else wait.Show();
            if (!d.More) { message.Text = got.Count == 0 ? $"Nothing found for \u201C{text}\u201D. Check the spelling, or try fewer words." : d.Missing.Count > 0 ? "No answer this time for: " + string.Join(", ", d.Missing) + "." : ""; return; }
            message.Text = "Still looking in the other catalogues";
        }
        message.Text = ""; wait.Done();
    }
    bool pale;
    /// The answers to the last words step back until the new ones are here.
    async Task Pale(int me) { pale = true; await Task.Delay(200); if (me == turn && pale) rows.Opacity = 0.35; }
    /// The same answers again, which the engine still has, with what you have done since.
    public async Task Fresh()
    {
        var text = box.Text.Trim(); if (text.Length < 2) text = ""; var me = turn;
        if (await Engine.Get($"find?q={Uri.EscapeDataString(text)}&kind={kind}&wait=0", Wire.Default.SearchData) is not { Error: null } d || me != turn) return;
        foreach (var r in d.Rows) r.Ready(); if (!d.More) Merge.Rows(got, d.Rows); if (text != "") best.Show(d.Best);
    }
    public void Land() => box.Focus(FocusState.Programmatic);
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; rows.ItemsSource = null; best.Sleep(); }
    public void Wake() { if (!asleep) return; asleep = false; rows.ItemsSource = got; best.Wake(); UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); }
}

/// The one title you most likely mean, large.
public sealed partial class BestCard : UserControl
{
    readonly Grid card = new() { Height = 236, HorizontalAlignment = HorizontalAlignment.Left, CornerRadius = new(16), RequestedTheme = ElementTheme.Dark, Background = new SolidColorBrush(Color.FromArgb(255, 32, 32, 38)) };
    readonly Image back = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }, cover = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly TextBlock name = new() { FontFamily = Look.Poster, FontSize = 44, LineHeight = 44, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, MaxLines = 1, TextTrimming = TextTrimming.CharacterEllipsis }, meta = new() { FontSize = 14.5, Opacity = 0.84, Margin = new(0, 4, 0, 0) }, text = new() { FontSize = 14, LineHeight = 21, Opacity = 0.84, MaxLines = 2, TextWrapping = TextWrapping.Wrap, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new(0, 8, 0, 0) };
    readonly StackPanel acts = new() { Orientation = Orientation.Horizontal, Spacing = 10, Margin = new(0, 14, 0, 0) }; readonly Border frame; Tile? t; int turn;
    public BestCard()
    {
        Visibility = Visibility.Collapsed; card.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); card.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) });
        var pic = new Grid { Children = { back, new Microsoft.UI.Xaml.Shapes.Rectangle { Fill = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(1, 0), GradientStops = { new() { Color = Color.FromArgb(0xF2, 14, 14, 18), Offset = 0 }, new() { Color = Color.FromArgb(0xC8, 14, 14, 18), Offset = 0.5 }, new() { Color = Color.FromArgb(0x30, 14, 14, 18), Offset = 1 } } } } } };
        Grid.SetColumnSpan(pic, 2); card.Children.Add(pic); frame = new Border { Width = 132, Height = 198, CornerRadius = new(8), Margin = new(19), Background = new SolidColorBrush(Color.FromArgb(0x1C, 255, 255, 255)), Child = cover }; card.Children.Add(frame);
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new(6, 0, 28, 0), MaxWidth = 640, HorizontalAlignment = HorizontalAlignment.Left, Children = { name, meta, text, acts } }; Grid.SetColumn(words, 1); card.Children.Add(words);
        SizeChanged += (_, e) => card.Width = Math.Min(1180, e.NewSize.Width);
        card.Tapped += (_, e) => { if (t is not null && Motion.Up<Button>(e.OriginalSource as DependencyObject) is null) MainWindow.Now.Page(t, cover); }; Content = card;
    }
    public async void Show(Tile? n)
    {
        if (n is not null && t is not null && Merge.Same(n, t)) { var had = t.Mine; t.Take(n); if (had != t.Mine) Acts(t); return; }
        var me = ++turn; var was = t; t = n; Look.Show(this, n is not null); if (n is null) { Sleep(); return; }
        name.Text = n.Title; Look.Put(meta, n.Meta); Look.Put(text, n.Blurb); Acts(n);
        var square = n.Kind is "music" or "album" or "person"; frame.Width = square ? 198 : 132; frame.CornerRadius = new(n.Kind == "person" ? 99 : 8);
        if (was is null) Motion.Enter(this, 0, 24);
        await Paint(n, me);
    }
    void Acts(Tile n)
    {
        var open = Look.Button("Open", "Act", () => MainWindow.Now.Page(n, cover)); acts.Children.Clear(); acts.Children.Add(open); if (n.Mine || n.Key is null || n.Kind is "person" or "album") return;
        Button b = null!; void Mark(bool on) { n.Mine = on; if (on && b.FocusState != FocusState.Unfocused) open.Focus(FocusState.Programmatic); b.IsEnabled = !on; b.Content = (n.Kind, on) switch { ("game", true) => "On your wishlist", ("game", _) => "Add to wishlist", ("music", true) => "Saved", ("music", _) => "Save it", (_, true) => "On your plan", _ => "Add to plan" }; if (!on) n.Id = null; }
        b = Look.Button("", "Act", async () => { Mark(true); if (await Engine.Post("do", new Ask { Op = "add", Key = n.Key }) is { Ok: true } a) { n.Id = a.Id; MainWindow.Now.Added(a, n.Title, n.Kind, null, n.Key, () => Mark(false)); } else { Mark(false); MainWindow.Now.Say("That did not work. Try again."); } }); Mark(false); acts.Children.Add(b);
    }
    async Task Paint(Tile n, int me)
    {
        cover.Source = back.Source = null; var c = await Art.Load(n.Poster ?? n.Wide, (int)frame.Width, null, frame.Height); if (me != turn) return; cover.Source = c; n.Picture = c; Motion.FadeIn(cover);
        var b = await ((n.Back ?? n.Wide) is { } wide ? Art.Load(wide, 900, null, 236) : Art.Load(n.Poster, 14)); if (me != turn || b is null) return; back.Source = b; Motion.FadeIn(back, 420);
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
    public static async void Toggle(string? id) { var same = id == Now; Stop(); if (id is not null && !same && !await Play(id)) MainWindow.Now.Say("There is no preview of this song"); }
    /// True once it can be heard. Also when something else was started meanwhile: then there is nothing to say about it.
    public static async Task<bool> Play(string id)
    {
        Stop();
        var me = ++turn; Now = id; Changed?.Invoke();
        var url = (await Engine.Get("preview?id=" + Uri.EscapeDataString(id), Wire.Default.UrlAnswer))?.Url;
        if (me != turn) return true;
        if (url is null) { Stop(); return false; }
        var ui = MainWindow.Now.DispatcherQueue; player = new() { Source = Windows.Media.Core.MediaSource.CreateFromUri(new Uri(url)), Volume = 0.6 };
        var heard = new TaskCompletionSource<bool>(); player.MediaOpened += (_, _) => heard.TrySetResult(true);
        player.MediaEnded += (_, _) => ui.TryEnqueue(() => { if (me == turn) Stop(); }); player.MediaFailed += (_, _) => ui.TryEnqueue(() => { if (me == turn) Stop(); heard.TrySetResult(false); }); player.Play();
        await Task.WhenAny(heard.Task, Task.Delay(8000)); return me != turn && !heard.Task.IsCompleted || heard.Task is { IsCompleted: true, Result: true };
    }
    public static void Stop() { turn++; player?.Dispose(); player = null; if (Now is null) return; Now = null; Changed?.Invoke(); }
}
