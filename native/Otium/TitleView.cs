using System.Collections.ObjectModel;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// The page of one title: what it is, every episode of it, pictures and trailers, who made it, what you did with it, and what is like it.
/// People and albums use the same page, without the buttons of a title.
public sealed partial class TitleView : UserControl, IScreen
{
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly Grid root = new(), two = Pair(), foot = Pair();
    readonly Hero hero = new() { Page = true };
    readonly StackPanel left = new() { Spacing = 30 }, right = new() { Spacing = 28 }, footLeft = new() { Spacing = 28 }, footRight = new() { Spacing = 28 }, songs = new() { Margin = new(56, 6, 56, 34), Visibility = Visibility.Collapsed }, reviews = new() { Margin = new(0, 0, 0, 34), Visibility = Visibility.Collapsed };
    readonly ItemsRepeater early = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5 }, rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5 }, late = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5 };
    readonly TextBlock message = new() { FontSize = 16, Opacity = 0.75, Margin = new(56, 0, 56, 40), TextWrapping = TextWrapping.Wrap };
    readonly EpisodesView eps;
    string? id, key; TitleData? data; readonly ObservableCollection<Row> first = [], people = [], near = []; bool asleep, busy, asked, met; double wasAt;
    readonly string? hear;
    public Color Ground => hero.Ground;
    public double Down => scroll.VerticalOffset;
    public UIElement? Face => scroll.VerticalOffset < 300 ? hero.Art_ : null;       // the cover that flies back to its shelf
    public event Action? Moved;

    static Grid Pair()
    {
        var g = new Grid { Margin = new(56, 10, 56, 34), ColumnSpacing = 64, RowSpacing = 30 };
        g.ColumnDefinitions.Add(new() { Width = new(1.75, GridUnitType.Star) }); g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); g.RowDefinitions.Add(new() { Height = GridLength.Auto }); g.RowDefinitions.Add(new() { Height = GridLength.Auto }); return g;
    }
    public TitleView(Tile t)
    {
        (id, key, hear) = (t.Id, t.Key, t.Hear); eps = new(() => data, (a, say) => Do(a, say), () => hero.Accent);
        two.Children.Add(left); two.Children.Add(right); Grid.SetColumn(right, 1); foot.Children.Add(footLeft); foot.Children.Add(footRight); Grid.SetColumn(footRight, 1);
        var page = new StackPanel(); foreach (var x in new UIElement[] { hero, songs, eps, early, two, rows, reviews, late, foot, message }) page.Children.Add(x);
        foreach (var r in new[] { early, rows, late }) r.ElementPrepared += Look.RowReady;
        early.ItemsSource = first; rows.ItemsSource = people; late.ItemsSource = near;
        scroll.Content = page; root.Children.Add(scroll); Content = root;
        scroll.ViewChanged += (_, _) => Moved?.Invoke();
        SizeChanged += (_, e) =>
        {
            hero.Fit(e.NewSize.Height); if (narrow != (narrow = e.NewSize.Width < 980)) Sides();
        };
        hero.Painted += () => { root.Background = new SolidColorBrush(hero.Ground); Moved?.Invoke(); };
        var small = t.Shape is "wide" or "thumb" or "chip" ? null : t.Picture; var shape = t.Shape;
        Loaded += (_, _) => { if (arrived) return; arrived = true; hero.Follow(scroll); hero.Start(small); UpdateLayout(); if (!hero.Land(shape)) Motion.Give("cover", null); };
        Loaded += (_, _) => Sound.Changed += Heard; Unloaded += (_, _) => Sound.Changed -= Heard;
        _ = hero.Show(new Tile { Title = t.Title, Meta = t.Meta ?? t.Sub, Back = t.Back ?? (t.Shape is "wide" or "thumb" ? t.Wide : null), Poster = t.Poster });
        _ = Load();
    }
    bool arrived, narrow;
    /// Two columns when there is room and something for both of them.
    void Sides()
    {
        foreach (var (a, b) in new[] { (left, right), (footLeft, footRight) })
        {
            var one = narrow || a.Children.Count == 0; Look.Show(a, a.Children.Count > 0); Look.Show(b, b.Children.Count > 0);
            Grid.SetColumn(b, one ? 0 : 1); Grid.SetRow(b, one ? 1 : 0); Grid.SetColumnSpan(a, narrow || b.Children.Count == 0 ? 2 : 1); Grid.SetColumnSpan(b, narrow ? 2 : 1); b.MaxWidth = one && !narrow ? 560 : double.PositiveInfinity; b.HorizontalAlignment = one && !narrow ? HorizontalAlignment.Left : HorizontalAlignment.Stretch;
            if (a.Parent is Grid g) { g.RowSpacing = a.Children.Count > 0 && b.Children.Count > 0 && one ? 30 : 0; Look.Show(g, a.Children.Count + b.Children.Count > 0 && !(g == foot && Person)); }
        }
    }

    string Which => id is not null ? "id=" + Uri.EscapeDataString(id) : "key=" + Uri.EscapeDataString(key ?? "");
    async Task Load()
    {
        var quick = await Engine.Get("page?" + Which, Wire.Default.TitleData);
        if (quick is { Error: null, Wait: false }) await Fill(quick, true);
        if (quick is null or { Loading: true } or { Wait: true })
        {
            message.Text = "Getting the details";
            var full = await Engine.Get("page?full=1&" + Which, Wire.Default.TitleData);
            message.Text = "";
            if (full is { Error: null, Wait: false }) await Fill(full, true); else if (data is null) message.Text = full?.Error ?? "This title could not be read just now. Check your connection and try again.";
        }
    }
    /// After a change: the same page again with fresh facts, without moving anything.
    async Task Again() { if (await Engine.Get("page?full=1&" + Which, Wire.Default.TitleData) is { Error: null, Wait: false } d) { await Fill(d, false); eps.Again(); } }

    bool Person => data?.Kind is "person" or "album";
    async Task Fill(TitleData d, bool shelvesToo)
    {
        data = d; id = d.Id ?? id; key = d.Key ?? key;
        if (asleep) return;
        await Task.WhenAny(hero.Show(new Tile { Title = d.Title, Eyebrow = d.Mine ? d.Sub ?? Label(d.Status) ?? "In your library" : Person ? d.Sub : d.Why, Meta = d.Meta, Blurb = d.Tagline, Back = d.Back ?? (d.Kind == "game" ? d.Wide : null), Poster = d.Poster, Logo = d.Logo }, true), Task.Delay(1));
        hero.Scores(d.Scores); if (d.Kind is "music" or "album") hero.Record(hero.Accent); Heard();
        Hold(() => { Top(d); Left(d); Right(d); Foot(d); Sides(); });
        if (d.HasEpisodes && !asked && d.Key is { } k) { asked = true; _ = eps.Load(k); }
        if (!shelvesToo) return;
        Shelves(d); Reviews(d); Songs(d);
        if (!met && !d.Loading && d.Cast.Count > 2 && d.Kind is "movie" or "tv" or "anime" && d.Key is { } who) { met = true; _ = Known(who); }
        if (!more && !d.Loading && !Person && d.Kind is not ("music" or "learning") && d.Key is { } of) { more = true; _ = Also(of); }
    }
    string? Label(string status) => data?.Statuses.FirstOrDefault(s => s.Value == status)?.Label;

    /// Rows that are already there stay as they are, so nothing jumps when the rest arrives.
    static void Lay(ObservableCollection<Row> to, List<Row> want)
    {
        for (var i = 0; i < want.Count; i++)
        {
            if (i < to.Count && to[i].Title == want[i].Title && to[i].Tiles.Count == want[i].Tiles.Count) continue;
            if (i < to.Count && to[i].Title == want[i].Title) to[i] = want[i]; else to.Insert(i, want[i]);
        }
        while (to.Count > want.Count) to.RemoveAt(to.Count - 1);
    }
    /// What is close to a title comes early: the rest of its series right under it, then what is like it, then more of its people.
    void Shelves(TitleData d)
    {
        var see = new List<Row>(); var pictures = new List<Row>(); var cast = new List<Row>(); var game = d.Kind == "game";
        if (d.Videos.Count > 0) see.Add(new Row { Title = game ? "Trailers and gameplay" : "Trailers and clips", Hint = $"{d.Videos.Count}", Shape = "video", Tiles = d.Videos }.Ready(t => Theatre.Open(d.Videos, t)));
        void Pictures(string title, string shape, List<Tile> all) { for (var i = 0; i < all.Count; i++) if (all[i].Title == "") all[i].Title = $"{title}, {i + 1} of {all.Count}"; if (all.Count > 0) pictures.Add(new Row { Title = title, Hint = all.Count > 1 ? $"{all.Count}" : "", Shape = shape, Tiles = all }.Ready(t => Viewer.Open(all, t, d.Title))); }
        Pictures(game ? "Screenshots" : "Pictures", "shot", d.Shots); Pictures(d.PostersTitle, "sheet", d.Posters);
        if (d.Badges.Count > 0) pictures.Add(new Row { Title = "Achievements", Shape = "badge", Tiles = d.Badges }.Ready(_ => { }));
        if (d.Cast.Count > 0) cast.Add(new Row { Title = d.CastTitle, Shape = "round", Tiles = d.Cast }.Ready());
        if (known is not null) cast.Add(known);
        if (d.Makers.Count > 0) cast.Add(new Row { Title = "Made by", Shape = "round", Tiles = d.Makers }.Ready());
        List<Row> series = [.. d.Rows.Where(r => r.Near).Select(r => r.Ready())], like = [.. d.Rows.Where(r => !r.Near).Select(r => r.Ready()), .. also];
        if (Person) { Lay(first, like); Lay(people, cast); Lay(near, pictures); }
        else if (game) { Lay(first, [.. see, .. pictures]); Lay(people, [.. like, .. series]); Lay(near, cast); }
        else if (d.Kind == "music") { Lay(first, []); Lay(people, [.. like, .. cast]); Lay(near, pictures); }
        else { Lay(first, series); Lay(people, [.. see, .. like.Take(1), .. pictures.Take(1), .. cast.Take(1), .. like.Skip(1)]); Lay(near, [.. cast.Skip(1), .. pictures.Skip(1)]); }
    }
    List<Row> also = []; bool more;
    async Task Also(string k)
    {
        if (await Engine.Get("also?key=" + Uri.EscapeDataString(k), Wire.Default.Section) is not { Rows.Count: > 0 } r || data is not { } d) return;
        also = [.. r.Rows.Select(x => x.Ready())]; if (!asleep) Shelves(d);
    }
    Row? known;
    async Task Known(string k)
    {
        if (await Engine.Get("known?key=" + Uri.EscapeDataString(k), Wire.Default.Row) is not { Tiles.Count: > 0 } r || data is not { } d) return;
        known = r.Ready(); if (!asleep) Shelves(d);
    }

    // ---------------------------------------------------------------- songs, with a way to hear each of them
    readonly List<(string Id, Button B)> plays = [];
    void Songs(TitleData d)
    {
        songs.Children.Clear(); plays.Clear(); Look.Show(songs, d.Songs.Count + d.Top.Count > 0);
        void List(string head, List<Tile> all)
        {
            if (all.Count == 0) return;
            songs.Children.Add(new TextBlock { Text = head, Style = Look.Of("Head"), Margin = new(0, songs.Children.Count > 0 ? 28 : 0, 0, 10) }); var box = new StackPanel { MaxWidth = 900, HorizontalAlignment = HorizontalAlignment.Stretch }; box.HorizontalAlignment = HorizontalAlignment.Left; songs.Children.Add(box); songs.SizeChanged += (_, e) => box.Width = Math.Min(900, e.NewSize.Width);
            const int few = 12; foreach (var t in all.Take(few)) box.Children.Add(Song(t));
            if (all.Count > few) { Button b = null!; b = Look.Button($"Show all {all.Count}", "Small", () => { box.Children.Remove(b); var more = all.Skip(few).Select(Song).ToList(); foreach (var m in more) box.Children.Add(m); Motion.Cascade(more, 0, 14, 22); Heard(); }); b.HorizontalAlignment = HorizontalAlignment.Left; b.Margin = new(0, 12, 0, 0); box.Children.Add(b); }
            Motion.Cascade(box.Children, 0, 16, 28);
        }
        List(d.SongsTitle ?? "Songs", d.Songs); List(d.TopTitle ?? "Most played", d.Top); Heard();
    }
    Grid Song(Tile t)
    {
        var g = new Grid { Height = 52, ColumnSpacing = 14, CornerRadius = new(10), Background = new SolidColorBrush(Color.FromArgb(0, 255, 255, 255)), Padding = new(8, 0, 8, 0), BackgroundTransition = new BrushTransition { Duration = TimeSpan.FromMilliseconds(140) } };
        foreach (var w in new[] { new GridLength(34), new GridLength(36), new GridLength(1, GridUnitType.Star), GridLength.Auto, GridLength.Auto }) g.ColumnDefinitions.Add(new() { Width = w });
        g.PointerEntered += (_, _) => g.Background = Look.Ink(0x14); g.PointerExited += (_, _) => g.Background = Look.Ink(0);
        var n = new TextBlock { Text = t.Next > 0 ? t.Next.ToString() : "", FontFamily = Look.Poster, FontSize = 20, Opacity = 0.6, VerticalAlignment = VerticalAlignment.Center, TextAlignment = TextAlignment.Right };
        var play = new Button { Style = Look.Of("Icon"), Width = 34, Height = 34, CornerRadius = new(17), Content = "\uE768", VerticalAlignment = VerticalAlignment.Center }; play.Click += (_, _) => Sound.Toggle(t.Hear); Look.Press(play); Called(play, $"Hear 30 seconds of {t.Title}"); if (t.Hear is not null) plays.Add((t.Hear, play)); Look.Show(play, t.Hear is not null);
        var name = new Button { Content = new TextBlock { Text = t.Title, FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis }, Style = Look.Of("Link"), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center }; name.Click += (_, _) => MainWindow.Now.Page(t); Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(name, t.Title);
        var sub = new TextBlock { Text = t.Sub ?? "", FontSize = 13, Opacity = 0.66, VerticalAlignment = VerticalAlignment.Center, MaxWidth = 280, TextTrimming = TextTrimming.CharacterEllipsis };
        var add = new Button { Style = Look.Of("Icon"), Content = t.Mine ? "\uE73E" : "\uE710", VerticalAlignment = VerticalAlignment.Center, IsEnabled = !t.Mine }; Called(add, t.Mine ? "Saved" : $"Save {t.Title}");
        add.Click += async (_, _) => { add.IsEnabled = false; if (await Engine.Post("do", new Ask { Op = "add", Key = t.Key }) is { Ok: true } a) { t.Mine = true; t.Id = a.Id; add.Content = "\uE73E"; Motion.Pop(add); await MainWindow.Now.Added(a, t.Title, "music", null, t.Key, () => { t.Mine = false; t.Id = null; add.Content = "\uE710"; add.IsEnabled = true; }); } else { add.IsEnabled = true; MainWindow.Now.Say("That did not work. Try again."); } };
        var all = new FrameworkElement[] { n, play, name, sub, add }; for (var i = 0; i < all.Length; i++) { Grid.SetColumn(all[i], i); g.Children.Add(all[i]); }
        return g;
    }
    Button? listen;
    void Heard()
    {
        foreach (var (i, b) in plays) b.Content = Sound.Now == i ? "\uE71A" : "\uE768";
        if (listen is not null) listen.Content = Sound.Now is not null && Sound.Now == (hear ?? data?.Hear) ? "Stop" : "Hear 30 seconds";
        hero.Play(Sound.Now is not null);
    }

    // ---------------------------------------------------------------- what others wrote
    void Reviews(TitleData d)
    {
        reviews.Children.Clear(); Look.Show(reviews, d.Reviews.Count > 0); if (d.Reviews.Count == 0) return;
        reviews.Children.Add(new TextBlock { Text = "What others wrote", Style = Look.Of("Head"), Margin = new(56, 0, 56, 12) }); var line = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 16, Margin = new(56, 0, 56, 0) };
        foreach (var r in d.Reviews)
        {
            var top = new Grid(); top.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); top.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
            top.Children.Add(new StackPanel { Children = { new TextBlock { Text = r.Title, FontSize = 14.5, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis }, new TextBlock { Text = "on " + (r.Sub ?? "TMDB"), FontSize = 12.5, Opacity = 0.62 } } });
            if (r.Meta is not null) { var s = new TextBlock { Text = r.Meta, FontFamily = Look.Poster, FontSize = 30, LineHeight = 32, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, Foreground = new SolidColorBrush(hero.Accent) }; Grid.SetColumn(s, 1); top.Children.Add(s); }
            var body = new TextBlock { Text = r.Blurb, FontSize = 14, LineHeight = 21, TextWrapping = TextWrapping.Wrap, TextTrimming = TextTrimming.CharacterEllipsis, MaxLines = 6, Opacity = 0.88, Margin = new(0, 12, 0, 0) };
            var b = new Button { Width = 380, Height = 226, Padding = new(20, 16, 20, 16), CornerRadius = new(14), BorderThickness = new(0), Background = Look.Ink(0x14), HorizontalContentAlignment = HorizontalAlignment.Stretch, VerticalContentAlignment = VerticalAlignment.Top, Content = new StackPanel { Children = { top, body } } };
            Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(b, $"Review by {r.Title}{(r.Meta is null ? "" : ", " + r.Meta)}"); b.Click += (_, _) => _ = Whole(r); b.PointerEntered += (_, _) => Motion.Spring(b, 1.015f); b.PointerExited += (_, _) => Motion.Spring(b, 1, 0.8f); line.Children.Add(b);
        }
        reviews.Children.Add(new ScrollViewer { Content = line, Padding = new(0, 4, 0, 4), HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false });
    }
    async Task Whole(Tile r)
    {
        var d = new ContentDialog { XamlRoot = XamlRoot, RequestedTheme = ElementTheme.Dark, Title = r.Title + (r.Meta is null ? "" : $", {r.Meta}"), CloseButtonText = "Close", CornerRadius = new(14), Content = new ScrollViewer { MaxHeight = 480, Padding = new(0, 0, 14, 0), Content = new TextBlock { Text = r.Blurb, FontSize = 14.5, LineHeight = 23, TextWrapping = TextWrapping.Wrap, IsTextSelectionEnabled = true } } };
        if (r.Url is not null) d.PrimaryButtonText = "Open it on " + (r.Sub ?? "TMDB");
        if (await d.ShowAsync() == ContentDialogResult.Primary) Look.Browse(r.Url);
    }

    // ---------------------------------------------------------------- buttons on the picture
    void Top(TitleData d)
    {
        hero.Buttons.Clear(); hero.Lead = null; listen = null; if (Person) { Hear(); Out(); return; } var game = d.Kind == "game"; var music = d.Kind == "music";
        void Add(Button b, bool lead = false) { hero.Buttons.Add(b); if (lead) { hero.Lead = b; hero.Dress(); } }
        if (d.Play is not null) Add(Look.Button("Play", "Act", () => { Look.Browse(d.Play); MainWindow.Now.Say($"Steam is starting {d.Title}"); }), true);
        if (d.Mine && d.Unit is not null && d.Status is "in_progress" or "planned" or "paused" && d.Unit is not null && (d.Total == 0 || d.Done < d.Total)) Add(Look.Button(d.Unit == "chapters" ? $"I read chapter {d.Done + 1}" : $"I watched episode {d.Done + 1}", "Act", () => Do(new Ask { Op = "step" })), true);
        else if (d.Mine && d.Status == "planned" && !game && !music) Add(Look.Button(d.Kind is "book" or "manga" ? "I read it" : "I watched it", "Act", () => Do(new Ask { Op = "set", Status = "completed" }, "Marked as finished")), true);
        else if (!d.Mine) Add(Look.Button(music ? "Save it" : game ? "Add to wishlist" : "Add to plan", "Act", () => Do(new Ask { Op = "add" })), true);
        if (!d.Mine && !music) Add(Look.Button(game ? "I played it" : d.Kind is "book" or "manga" ? "I read it" : "I've seen it", "Act", () => Do(new Ask { Op = "set", Status = "completed" }, "Added as finished. Rate it below if you like.")));
        if (d.Videos.Count > 0) Add(Look.Button("Trailer", "Act", () => Theatre.Open(d.Videos, d.Videos[0]))); else if (d.Trailer is not null) Add(Look.Button("Trailer", "Act", () => Look.Browse(d.Trailer)));
        Hear();
        if (d.Mine)
        {
            var heart = new Button { Style = Look.Of("Act"), Width = 42, Padding = new(0), Content = new FontIcon { Glyph = d.Favorite ? "\uEB52" : "\uEB51", FontSize = 17 } };
            Called(heart, d.Favorite ? "Remove from favourites" : "Add to favourites"); heart.Click += (_, _) => Do(new Ask { Op = "set", Favorite = !d.Favorite }, d.Favorite ? "No longer a favourite" : "One of your favourites"); Add(heart);
        }
        else Add(Look.Button("Not for me", "Act", async () => { await Engine.Post("do", new Ask { Op = "no", Key = d.Key }); MainWindow.Now.Say($"{d.Title} will not be suggested again", async () => await Engine.Post("do", new Ask { Op = "forget", Key = d.Key })); MainWindow.Now.Back(); }));
        Out();
        void Hear() { if ((hear ?? d.Hear ?? d.Songs.FirstOrDefault()?.Hear) is { } h) { listen = Look.Button("Hear 30 seconds", "Act", () => Sound.Toggle(h)); hero.Buttons.Add(listen); if (Sound.Now == h) listen.Content = "Stop"; } }
        void Out() { if (d.Url is not null && Uri.TryCreate(d.Url, UriKind.Absolute, out var u)) hero.Buttons.Add(Look.Button("Open on " + Site(u.Host), "Act", () => Look.Browse(d.Url))); }
    }
    static readonly (string Part, string Name)[] Sites = [("steam", "Steam"), ("spotify", "Spotify"), ("wikipedia", "Wikipedia"), ("themoviedb", "TMDB"), ("simkl", "Simkl"), ("anilist", "AniList"), ("myanimelist", "MyAnimeList"), ("openlibrary", "Open Library"), ("apple", "Apple Books"), ("deezer", "Deezer"), ("letterboxd", "Letterboxd"), ("imdb", "IMDb"), ("epicgames", "Epic Games"), ("tvmaze", "TVmaze")];
    static string Site(string host) => Sites.FirstOrDefault(s => host.Contains(s.Part)).Name ?? host.Replace("www.", "");
    static void Called(FrameworkElement e, string text) { Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(e, text); ToolTipService.SetToolTip(e, text); }

    async void Do(Ask a, string? say = null)
    {
        if (busy || data is not { } d) return;
        busy = true; a.Id = d.Id; if (d.Id is null) a.Key = d.Key;
        var got = await Engine.Post("do", a);
        busy = false;
        if (got is not { Ok: true }) { MainWindow.Now.Say(got?.Error ?? "That did not work. Try again."); return; }
        var fresh = d.Id is null;
        id = got.Id ?? id;
        if (fresh) await MainWindow.Now.Added(got, d.Title, d.Kind, say, d.Key, () => { id = null; key = d.Key; _ = Again(); });
        else if (a.Op == "step") MainWindow.Now.Say(got.Finished ? $"Finished {d.Title}. How was it? Rate it below." : a.By is > 1 ? $"Counted {a.By} episodes" : a.By is < 0 ? "Set back" : "Counted");
        else if (say is not null) MainWindow.Now.Say(say);
        await Again(); MainWindow.Now.Stale();
        if (data?.Places.Any(p => p.State == "sending") == true) { await Task.Delay(3500); await Again(); }
    }

    // ---------------------------------------------------------------- yours, and the text
    static readonly string[] Words = ["", "Unbearable", "Awful", "Bad", "Weak", "So so", "Fine", "Good", "Very good", "Great", "A favourite"];
    static StackPanel Part(string head, params UIElement[] body) { var p = new StackPanel { Spacing = 12 }; p.Children.Add(new TextBlock { Text = head, Style = Look.Of("Head") }); foreach (var b in body) p.Children.Add(b); return p; }
    void Left(TitleData d)
    {
        left.Children.Clear();
        if (d.Statuses.Count > 1)
        {
            var line = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
            foreach (var s in d.Statuses)
            {
                var b = new RadioButton { Content = s.Label, Style = Look.Of("Pill"), GroupName = "status" + GetHashCode(), IsChecked = d.Mine && s.Value == d.Status };
                b.Click += (_, _) => { if (data?.Status != s.Value || data?.Mine != true) Do(new Ask { Op = "set", Status = s.Value }, $"{d.Title}: {s.Label.ToLower()}"); }; line.Children.Add(b);
            }
            var rate = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 5 }; var dots = new List<Button>(); var said = new TextBlock { Style = Look.Of("Soft"), VerticalAlignment = VerticalAlignment.Center, Margin = new(10, 0, 0, 0) };
            var full = new SolidColorBrush(hero.Accent); var empty = Look.Ink(0x1F); var dark = new SolidColorBrush(Color.FromArgb(255, 11, 11, 14)); var light = Look.Ink(255);
            void Fill(double to, bool try_) { for (var i = 0; i < dots.Count; i++) { var on = to >= i + 1 - 0.01; dots[i].Background = on ? full : empty; dots[i].Foreground = on ? dark : light; } said.Text = try_ ? $"{to:0}: {Words[(int)to]}" : to > 0 ? $"You gave it {to:0.#}" : "Not rated yet"; }
            for (var n = 1; n <= 10; n++)
            {
                var v = n; var b = new Button { Content = n.ToString(), Width = 36, Height = 36, Padding = new(0), CornerRadius = new(18), BorderThickness = new(0), FontSize = 14, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold };
                b.Resources["ButtonBackgroundPointerOver"] = b.Resources["ButtonBackgroundPressed"] = full; b.Resources["ButtonForegroundPointerOver"] = b.Resources["ButtonForegroundPressed"] = dark;
                Called(b, $"Rate it {n} of 10"); ToolTipService.SetToolTip(b, null); b.PointerEntered += (_, _) => { Fill(v, true); Motion.Spring(b, 1.14f); }; b.PointerExited += (_, _) => Motion.Spring(b, 1, 0.8f); b.GotFocus += (_, _) => { if (b.FocusState == FocusState.Keyboard) Fill(v, true); }; b.LostFocus += (_, _) => Fill(d.MyRating, false);
                b.Click += (_, _) => { Motion.Pop(b); Do(new Ask { Op = "set", Rating = Math.Round(d.MyRating) == v ? 0 : v }, Math.Round(d.MyRating) == v ? "Rating removed" : $"You gave it {v}"); }; dots.Add(b); rate.Children.Add(b);
            }
            rate.PointerExited += (_, _) => Fill(d.MyRating, false); rate.Background = Look.Ink(0); rate.Children.Add(said); Fill(d.MyRating, false);
            var mine = Part("Yours", new ScrollViewer { Content = line, HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled }, rate);
            if (d.Mine && d.Unit is not null)
            {
                var one = d.Unit == "chapters" ? "Chapter" : "Episode"; var count = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 };
                Button Step(string glyph, int by, string name) { var b = new Button { Style = Look.Of("Icon"), Content = glyph }; Called(b, name); b.Click += (_, _) => Do(new Ask { Op = "step", By = by }); return b; }
                count.Children.Add(Step("\uE738", -1, "One less")); count.Children.Add(new TextBlock { Text = d.Total > 0 ? $"{one} {d.Done} of {d.Total}" : $"{one} {d.Done}", FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center, MinWidth = 130, TextAlignment = TextAlignment.Center }); count.Children.Add(Step("\uE710", 1, "One more"));
                mine.Children.Add(count);
            }
            left.Children.Add(mine);
        }
        if (!string.IsNullOrEmpty(d.Text) || d.Genres.Count > 0)
        {
            var about = Part(Person ? d.Kind == "album" ? "About this album" : "Life and work" : "About");
            if (d.Genres.Count > 0) { var g = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 }; foreach (var x in d.Genres) { var b = Look.Button(x.Label, "Small", () => MainWindow.Now.List(x.Value)); ToolTipService.SetToolTip(b, "Everything in " + x.Label); g.Children.Add(b); } about.Children.Add(g); }
            if (!string.IsNullOrEmpty(d.Text)) about.Children.Add(Long(d.Text, 6));
            if (!string.IsNullOrEmpty(d.Themes)) about.Children.Add(new TextBlock { Text = "Themes: " + d.Themes, Style = Look.Of("Soft"), MaxWidth = 760, HorizontalAlignment = HorizontalAlignment.Left });
            left.Children.Add(about);
        }
        if (!string.IsNullOrEmpty(d.Story)) left.Children.Add(Part("In more detail", Long(d.Story, 5)));
        if (d.Mine)
        {
            if (notes is null) MakeNotes();
            if (!unsaved && notes!.Text != d.Notes) { notes.Text = d.Notes; unsaved = false; }
            left.Children.Add(frame);
        }
    }
    /// Text that opens when there is more of it than fits.
    readonly HashSet<string> opened = [];
    StackPanel Long(string text, int lines)
    {
        var t = new TextBlock { Text = text, FontSize = 15.5, LineHeight = 25, TextWrapping = TextWrapping.Wrap, TextTrimming = TextTrimming.WordEllipsis, MaxLines = opened.Contains(text) ? 0 : lines, Opacity = 0.9, IsTextSelectionEnabled = true }; var p = new StackPanel { MaxWidth = 760, HorizontalAlignment = HorizontalAlignment.Left, Spacing = 8, Children = { t } };
        var b = Look.Button(opened.Contains(text) ? "Show less" : "Read more", "Small", () => { }); b.HorizontalAlignment = HorizontalAlignment.Left; b.Visibility = opened.Contains(text) ? Visibility.Visible : Visibility.Collapsed; p.Children.Add(b);
        t.IsTextTrimmedChanged += (_, _) => { if (t.IsTextTrimmed) b.Visibility = Visibility.Visible; };
        b.Click += (_, _) => { if (opened.Add(text)) { t.MaxLines = 0; b.Content = "Show less"; Motion.FadeIn(t); } else { opened.Remove(text); t.MaxLines = lines; b.Content = "Read more"; } }; return p;
    }
    void Foot(TitleData d)
    {
        footLeft.Children.Clear(); footRight.Children.Clear(); Look.Show(foot, !Person);
        if (d.Places.Count > 0)
        {
            var list = new StackPanel { Spacing = 14, MaxWidth = 620, HorizontalAlignment = HorizontalAlignment.Left, MinWidth = 420 };
            foreach (var p in d.Places)
            {
                var g = new Grid { ColumnSpacing = 12 }; g.ColumnDefinitions.Add(new() { Width = new(22) }); g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); g.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
                var there = p.State == "there";
                g.Children.Add(new FontIcon { Glyph = there ? "\uE73E" : p.State == "failed" ? "\uE783" : p.State == "sending" ? "\uE895" : "\uE710", FontSize = 14, Opacity = there ? 1 : 0.65, VerticalAlignment = VerticalAlignment.Top, Margin = new(0, 4, 0, 0), Foreground = new SolidColorBrush(there ? hero.Accent : Microsoft.UI.Colors.White) });
                var words = new StackPanel(); words.Children.Add(new TextBlock { Text = p.Site, FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }); words.Children.Add(new TextBlock { Text = p.Text, Style = Look.Of("Soft"), FontSize = 13 }); Grid.SetColumn(words, 1); g.Children.Add(words);
                if (p.Button is not null) { var b = Look.Button(p.Button, "Small", () => Place(p)); b.VerticalAlignment = VerticalAlignment.Center; Grid.SetColumn(b, 2); g.Children.Add(b); }
                list.Children.Add(g);
            }
            footLeft.Children.Add(Part("On your other sites", list));
        }
        Facts(footRight, "Your ratings", d.Ratings); Facts(footRight, "Your dates", d.Dates);
        if (d.Mine)
        {
            var b = Look.Button(d.Manual ? "Remove from my library" : "Hide it here", "Small", async () =>
            {
                var a = await Engine.Post("do", new Ask { Op = "remove", Id = id });
                if (a is not { Ok: true }) return;
                var was = id; MainWindow.Now.Stale(); MainWindow.Now.Say(a.Hidden ? $"{d.Title} is hidden here. Nothing changed on the other sites." : $"{d.Title} is removed", a.Hidden ? async () => { await Engine.Post("do", new Ask { Op = "restore", Id = was }); MainWindow.Now.Stale(); } : null); MainWindow.Now.Back();
            });
            b.HorizontalAlignment = HorizontalAlignment.Left; footRight.Children.Add(b);
        }
    }

    // One box for as long as the page is open: what you are typing survives a refresh, and is saved when you pause, leave or close.
    TextBox? notes; StackPanel? frame; bool unsaved, moving, wrote; readonly DispatcherTimer pause = new() { Interval = TimeSpan.FromSeconds(1.2) };
    void MakeNotes()
    {
        notes = new TextBox { Text = data!.Notes, PlaceholderText = "Only you see this", AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, MinHeight = 84, MaxWidth = 760, FontSize = 15, Padding = new(16, 12, 16, 12), CornerRadius = new(14), Background = new SolidColorBrush(Color.FromArgb(0x14, 255, 255, 255)) };
        frame = Part("Your notes", notes);
        notes.TextChanged += (_, _) => { if (data is not null && notes.Text != data.Notes) { unsaved = true; pause.Stop(); pause.Start(); } };
        notes.LostFocus += async (_, _) => { if (moving) return; await Save(); if (wrote) { wrote = false; MainWindow.Now.Say("Note saved"); } };
        pause.Tick += (_, _) => _ = Save();
    }
    public async Task Save()
    {
        pause.Stop(); if (!unsaved || notes is null || data is null) return;
        var text = notes.Text; unsaved = false;
        if (await Engine.Post("do", new Ask { Op = "set", Id = id, Notes = text }) is { Ok: true }) { data.Notes = text; wrote = true; } else unsaved = true;
    }

    // ---------------------------------------------------------------- facts, and the other sites
    void Facts(StackPanel to, string head, List<Choice> all)
    {
        if (all.Count == 0) return;
        var g = new Grid { ColumnSpacing = 18, RowSpacing = 8 }; g.ColumnDefinitions.Add(new() { Width = new(118) }); g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) });
        for (var i = 0; i < all.Count; i++)
        {
            g.RowDefinitions.Add(new() { Height = GridLength.Auto });
            var a = new TextBlock { Text = all[i].Label, Style = Look.Of("Soft") }; var b = new TextBlock { Text = all[i].Value, FontSize = 14, TextWrapping = TextWrapping.Wrap, IsTextSelectionEnabled = true };
            Grid.SetRow(a, i); Grid.SetRow(b, i); Grid.SetColumn(b, 1); g.Children.Add(a); g.Children.Add(b);
        }
        to.Children.Add(Part(head, g));
    }
    void Right(TitleData d)
    {
        right.Children.Clear();
        if (d.Where is not null)
        {
            var w = Part(d.Kind is "book" or "manga" ? "Where to read" : "Where to watch", new TextBlock { Text = d.Where, FontSize = 14.5, TextWrapping = TextWrapping.Wrap });
            if (d.WhereLink is not null) { var b = Look.Button("See the options", "Small", () => Look.Browse(d.WhereLink)); b.HorizontalAlignment = HorizontalAlignment.Left; w.Children.Add(b); }
            right.Children.Add(w);
        }
        Facts(right, "Facts", d.Facts); Facts(right, d.NeedsTitle ?? "What your PC needs", d.Needs);
    }
    async void Place(Spot p)
    {
        if (p.State is "off" or "failed" || p.Button == "Send")
        {
            if (p.State == "off" && !await MainWindow.Now.Sure($"Send your changes to {p.Site}?", $"From now on, titles you add, rate or finish here are also changed on your {p.Site} account. Nothing is ever deleted there. You can switch this off under Accounts.", "Turn on")) return;
            await Engine.Post("send", new Ask { Id = id, Service = p.State == "off" ? p.Key : null }); await Again(); await Task.Delay(3000); await Again(); return;
        }
        Look.Browse(p.Url); await Engine.Post("opened", new Ask { Id = id, Service = p.Key }); await Again();
    }

    /// The buttons are made anew after every change. Whoever moves with the keyboard stays where they were.
    void Hold(Action remake)
    {
        var at = Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(XamlRoot) as Control; UIElement[] parts = [hero, left, right, foot];
        var (part, nth) = (-1, -1); var how = at?.FocusState ?? FocusState.Programmatic;
        for (var i = 0; i < parts.Length && at is not null && nth < 0; i++) { nth = Stops(parts[i]).IndexOf(at); part = i; }
        var writing = notes is not null && ReferenceEquals(at, notes); var caret = notes?.SelectionStart ?? 0;
        moving = true; remake();
        if (writing) { UpdateLayout(); notes!.Focus(how); notes.SelectionStart = caret; }
        DispatcherQueue.TryEnqueue(() => moving = false);
        if (writing || nth < 0 && !landing) return;
        UpdateLayout(); var now = Stops(parts[Math.Max(0, nth < 0 ? 0 : part)]);
        if (now.Count > 0) { now[Math.Clamp(nth, 0, now.Count - 1)].Focus(how == FocusState.Unfocused || landing ? FocusState.Programmatic : how); landing = false; }
    }
    static List<Control> Stops(DependencyObject top)
    {
        var all = new List<Control>();
        void Walk(DependencyObject o) { for (var i = 0; i < VisualTreeHelper.GetChildrenCount(o); i++) { var c = VisualTreeHelper.GetChild(o, i); if (c is Microsoft.UI.Xaml.Controls.Primitives.ButtonBase { IsTabStop: true, Visibility: Visibility.Visible } b) all.Add(b); else Walk(c); } }
        Walk(top); return all;
    }
    bool landing;
    public void Land() { if (hero.Buttons.FirstOrDefault() is Control c) c.Focus(FocusState.Programmatic); else landing = true; }
    public void Sleep() { if (asleep) return; asleep = true; wasAt = scroll.VerticalOffset; Sound.Stop(); hero.Sleep(); eps.Sleep(); early.ItemsSource = rows.ItemsSource = late.ItemsSource = null; }
    public async void Wake()
    {
        if (!asleep) return;
        asleep = false; if (data is { } was) Shelves(was); early.ItemsSource = first; rows.ItemsSource = people; late.ItemsSource = near; eps.Wake(); UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); await hero.Wake(null);
        if (data is { } d) { Left(d); Right(d); Foot(d); Shelves(d); }
    }
}
