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
    readonly ItemsRepeater early = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5, Layout = new Shelving() }, rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5, Layout = new Shelving() }, late = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5, Layout = new Shelving() };
    readonly TextBlock message = new() { FontSize = 16, Opacity = 0.75, Margin = new(56, 0, 56, 40), TextWrapping = TextWrapping.Wrap };
    readonly EpisodesView eps; readonly FeatsView feats = new(); readonly Waiting wait;
    string? id, key; TitleData? data; readonly ObservableCollection<Row> first = [], people = [], near = []; bool asleep, asked, counted, met; double wasAt;
    readonly string? hear; readonly Tile from;          // the cover this page was opened from
    public Color Ground => hero.Ground;
    public Color Scrim => hero.Scrim;
    public bool Night => scroll.VerticalOffset < hero.ActualHeight - 56;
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
        (id, key, hear, from) = (t.Id, t.Key, t.Hear, t); eps = new(() => data, (a, say) => Do(a, say), () => hero.Tone);
        two.Children.Add(left); two.Children.Add(right); Grid.SetColumn(right, 1); foot.Children.Add(footLeft); foot.Children.Add(footRight); Grid.SetColumn(footRight, 1);
        var page = new StackPanel(); foreach (var x in new UIElement[] { hero, Look.Under(), songs, eps, feats, early, two, rows, reviews, late, foot, message, wait = t.Kind is "person" or "album" || t.Shape == "round" ? Waiting.Page("tall", "tall") : Waiting.Page("round", "tall") }) page.Children.Add(x);
        foreach (var r in new[] { early, rows, late }) r.ElementPrepared += Look.RowReady;
        early.ItemsSource = first; rows.ItemsSource = people; late.ItemsSource = near;
        page.BringIntoViewRequested += (_, e) => { if (moving) e.Handled = true; }; scroll.Content = page; root.Children.Add(scroll); Content = root;
        scroll.ViewChanged += (_, _) => Moved?.Invoke();
        SizeChanged += (_, e) =>
        {
            hero.Fit(e.NewSize.Height); if (narrow != (narrow = e.NewSize.Width < 980)) Sides();
        };
        hero.Painted += () => { root.Background = new SolidColorBrush(hero.Ground); if (data is not null) own?.Show(data); Moved?.Invoke(); }; hero.SizeChanged += (_, _) => Moved?.Invoke();
        Look.Hold(scroll); foreach (var part in new UIElement[] { songs, eps, feats, reviews, foot }) part.CanBeScrollAnchor = true; feats.Came += () => { if (!asleep && data is { } d) Shelves(d); };
        var small = t.Shape is "wide" or "thumb" or "chip" ? null : t.Picture; var shape = t.Shape;
        Loaded += (_, _) => { if (arrived) return; arrived = true; hero.Follow(scroll); hero.Start(small); UpdateLayout(); if (!hero.Land(shape)) Motion.Give("cover", null); };
        Loaded += (_, _) => Sound.Changed += Heard; Unloaded += (_, _) => Sound.Changed -= Heard;
        _ = hero.Show(new Tile { Title = t.Title, Meta = t.Meta ?? t.Sub, Back = t.Back ?? (t.Shape is "wide" or "thumb" ? t.Wide : null), Poster = t.Poster });
        _ = Load();
    }
    bool arrived, narrow; readonly long born = Environment.TickCount64;      // the key that opened the page, still held down, must not start the game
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

    string Which => (id is null ? "" : "id=" + Uri.EscapeDataString(id) + "&") + (key is null ? "" : "key=" + Uri.EscapeDataString(key));
    int changes;
    /// What you did while an answer was on its way is newer than the answer.
    async Task<TitleData?> Read(bool full)
    {
        var me = changes; var d = await Engine.Get((full ? "page?full=1&" : "page?") + Which, Wire.Default.TitleData);
        if (me != changes && d is { Error: null } && data is { } now) d.Own(now); return d;
    }
    async Task Load()
    {
        var quick = await Read(false);
        if (quick is { Error: null, Wait: false }) await Fill(quick);
        if (quick is null or { Loading: true } or { Wait: true })
        {
            message.Text = "Getting the details"; if (data is not null) wait.Form("tall"); wait.Show();
            var full = await Read(true);
            message.Text = ""; wait.Done();
            if (full is { Error: null, Wait: false }) await Fill(full); else if (data is null) message.Text = full?.Error ?? "This title could not be read just now. Check your connection and try again.";
            // one of the catalogues asked us to wait: what is missing is fetched a little later, without a word
            for (var i = 0; i < 2 && full is { Part: true, Error: null }; i++) { await Task.Delay(35000); if (!IsLoaded || asleep) return; full = await Read(true); if (full is { Error: null, Wait: false } && !asleep) await Fill(full); }
        }
    }
    /// After a change: your part of the page, as it is kept now. Only this PC is asked, never the internet, and the rest of the page stays as it is.
    async Task Again()
    {
        var me = changes; if (data is null || await Engine.Get((Person ? "page?full=1&" : "page?") + Which, Wire.Default.TitleData) is not { Error: null, Wait: false } d || me != changes || data is not { } now) return;
        id = d.Id; now.Own(d); now.Wear(d); if (Person || d is { Loading: false, Rows.Count: > 0 }) now.Rows = d.Rows;
        if (asleep) return;
        Yours(foot: true); Shelves(now);
        static string Marks(TitleData t) => string.Concat(t.Songs.Concat(t.Top).Select(s => s.Mine ? '1' : '0')); if (Marks(d) is { Length: > 0 } fresh && fresh != Marks(now)) { (now.Songs, now.Top) = (d.Songs, d.Top); Hold(() => Songs(now)); }
    }
    /// Something changed on another screen: also the rows that came later are asked again.
    public async Task Fresh() { await Again(); if (asleep || data?.Key is not { } k) return; if (known is not null) _ = Known(k); if (more) _ = Also(k); }
    /// What is about you: the line over the name, the buttons, your rating, the episodes you have seen.
    void Yours(bool clicked = false, bool foot = false) { if (asleep || data is not { } d) return; _ = hero.Show(Banner(d), true); Hold(() => { Top(d, clicked); Left(d); if (foot) Foot(d); Sides(); eps.Again(); }); }
    Tile Banner(TitleData d) => new() { Title = d.Title, Eyebrow = d.Mine ? d.Sub ?? Label(d.Status) ?? "In your library" : Person ? d.Sub : d.Why, Meta = d.Meta, Blurb = d.Tagline, Back = d.Back ?? (d.Kind == "game" ? d.Wide : null), Poster = d.Poster, Logo = d.Logo };
    /// The cover you came from learns what happened here, before you are back at it.
    public void Tell(Tile t)
    {
        if (data is not { } d || Person) return;
        if (d.Mine && !t.Mine && t.Id is null) { (t.Id, t.AddedUid) = (id, added ?? ""); t.Own(true); if (t.Holder is UIElement el) Look.Tick(el); } else if (!d.Mine && t.AddedUid is not null) Lost();
    }
    void Lost() { from.AddedUid = null; from.Id = null; from.Own(false); }
    string? added;

    bool Person => data?.Kind is "person" or "album";
    async Task Fill(TitleData d)
    {
        data = d; id = d.Id ?? id; key = d.Key ?? key;
        if (asleep) return;
        await Task.WhenAny(hero.Show(Banner(d), true), Task.Delay(1));
        hero.Scores(d.Scores); hero.Change = Person ? null : Dress; if (d.Kind is "music" or "album") hero.Record(hero.Accent); Heard();
        Hold(() => { Top(d); Left(d); Right(d); Foot(d); Sides(); Reviews(d); Songs(d); });
        if (d.HasEpisodes && !asked && d.Key is { } k) { asked = true; _ = eps.Load(k); }
        if (d.HasFeats && !counted && id is { } mine) { counted = true; _ = feats.Load(mine); }
        Shelves(d);
        if (!met && !d.Loading && d.Cast.Count > 2 && d.Kind is "movie" or "tv" or "anime" && d.Key is { } who) { met = true; _ = Known(who); }
        if (!more && !d.Loading && !Person && d.Kind is not ("music" or "learning") && d.Key is { } of) { more = true; _ = Also(of); }
    }
    string? Label(string status) => data?.Statuses.FirstOrDefault(s => s.Value == status)?.Label;

    /// What is close to a title comes early: the rest of its series right under it, then what is like it, then more of its people.
    void Shelves(TitleData d)
    {
        var see = new List<Row>(); var pictures = new List<Row>(); var cast = new List<Row>(); var game = d.Kind == "game";
        if (d.Videos.Count > 0) see.Add(new Row { Title = game ? "Trailers and gameplay" : "Trailers and clips", Hint = $"{d.Videos.Count}", Shape = "video", Tiles = d.Videos }.Ready(t => Theatre.Open(d.Videos, t)));
        void Pictures(string title, string shape, List<Tile> all) { for (var i = 0; i < all.Count; i++) if (all[i].Title == "") all[i].Title = $"{title}, {i + 1} of {all.Count}"; if (all.Count > 0) pictures.Add(new Row { Title = title, Hint = all.Count > 1 ? $"{all.Count}" : "", Shape = shape, Tiles = all }.Ready(t => Viewer.Open(all, t, d.Title, Person ? null : new Tile { Id = id, Key = key, Kind = d.Kind, Title = d.Title }))); }
        Pictures(game ? "Screenshots" : "Pictures", "shot", d.Shots); Pictures(d.PostersTitle, "sheet", d.Posters);
        if (d.Badges.Count > 0 && !feats.Has) pictures.Add(new Row { Title = "Achievements", Shape = "badge", Tiles = d.Badges }.Ready(_ => { }));
        if (d.Cast.Count > 0) cast.Add(new Row { Title = d.CastTitle, Shape = "round", Tiles = d.Cast }.Ready());
        if (known is not null) cast.Add(known);
        if (d.Makers.Count > 0) cast.Add(new Row { Title = "Made by", Shape = "round", Tiles = d.Makers }.Ready());
        List<Row> series = [.. d.Rows.Where(r => r.Near).Select(r => r.Ready())], like = [.. d.Rows.Where(r => !r.Near).Select(r => r.Ready()), .. also];
        if (Person) { Merge.Rows(first, like); Merge.Rows(people, cast); Merge.Rows(near, pictures); }
        else if (game) { Merge.Rows(first, [.. see, .. pictures]); Merge.Rows(people, [.. like, .. series]); Merge.Rows(near, cast); }
        else if (d.Kind == "music") { Merge.Rows(first, []); Merge.Rows(people, [.. like, .. cast]); Merge.Rows(near, pictures); }
        else { Merge.Rows(first, series); Merge.Rows(people, [.. see, .. like.Take(1), .. pictures.Take(1), .. cast.Take(1), .. like.Skip(1)]); Merge.Rows(near, [.. cast.Skip(1), .. pictures.Skip(1)]); }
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
            if (all.Count > few) { Button b = null!; b = Look.Button($"Show all {all.Count}", "Small", () => Look.Grow(box, () => { box.Children.Remove(b); var more = all.Skip(few).Select(Song).ToList(); foreach (var m in more) box.Children.Add(m); Motion.Cascade(more, 0, 14, 22); Heard(); })); b.HorizontalAlignment = HorizontalAlignment.Left; b.Margin = new(0, 12, 0, 0); box.Children.Add(b); }
            Motion.Cascade(box.Children, 0, 16, 28);
        }
        List(d.SongsTitle ?? "Songs", d.Songs); List(d.TopTitle ?? "Most played", d.Top); Heard();
    }
    Grid Song(Tile t)
    {
        var g = new Grid { Height = 52, ColumnSpacing = 14, CornerRadius = new(10), Background = Look.Ink(0), Padding = new(8, 0, 8, 0), BackgroundTransition = new BrushTransition { Duration = TimeSpan.FromMilliseconds(140) } };
        foreach (var w in new[] { new GridLength(34), new GridLength(36), new GridLength(1, GridUnitType.Star), GridLength.Auto, GridLength.Auto }) g.ColumnDefinitions.Add(new() { Width = w });
        g.PointerEntered += (_, _) => g.Background = Look.Ink(0x14); g.PointerExited += (_, _) => g.Background = Look.Ink(0);
        var n = Look.Caps(t.Next > 0 ? t.Next.ToString() : "", 20); n.Opacity = 0.6; n.TextAlignment = TextAlignment.Right;
        var play = new Button { Style = Look.Of("Icon"), Width = 34, Height = 34, CornerRadius = new(17), Content = "\uE768", VerticalAlignment = VerticalAlignment.Center }; play.Click += (_, _) => Sound.Toggle(t.Hear); Look.Press(play); Called(play, $"Hear 30 seconds of {t.Title}"); if (t.Hear is not null) plays.Add((t.Hear, play)); Look.Show(play, t.Hear is not null);
        var name = new Button { Content = new TextBlock { Text = t.Title, FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis }, Style = Look.Of("Link"), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center }; name.Click += (_, _) => MainWindow.Now.Page(t); Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(name, t.Title);
        var sub = new TextBlock { Text = t.Sub ?? "", FontSize = 13, Opacity = 0.66, VerticalAlignment = VerticalAlignment.Center, MaxWidth = 280, TextTrimming = TextTrimming.CharacterEllipsis };
        var add = new Button { Style = Look.Of("Icon"), Content = t.Mine ? "\uE73E" : "\uE710", VerticalAlignment = VerticalAlignment.Center, IsEnabled = !t.Mine }; Called(add, t.Mine ? "Saved" : $"Save {t.Title}");
        void Mark(bool on) { t.Mine = on; add.Content = on ? "\uE73E" : "\uE710"; add.IsEnabled = !on; if (!on) t.Id = null; }
        add.Click += async (_, _) => { Mark(true); Motion.Pop(add); if (await Engine.Post("do", new Ask { Op = "add", Key = t.Key }) is { Ok: true } a) { t.Id = a.Id; MainWindow.Now.Added(a, t.Title, "music", null, t.Key, () => Mark(false), this); } else { Mark(false); MainWindow.Now.Say("That did not work. Try again."); } };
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
            if (r.Meta is not null) { var s = Look.Caps(r.Meta, 30); s.Foreground = new SolidColorBrush(Prefs.On(hero.Accent, 4.6)); Grid.SetColumn(s, 1); top.Children.Add(s); }
            var body = new TextBlock { Text = r.Blurb, FontSize = 14, LineHeight = 21, TextWrapping = TextWrapping.Wrap, TextTrimming = TextTrimming.CharacterEllipsis, MaxLines = 6, Opacity = 0.88, Margin = new(0, 12, 0, 0) };
            var b = new Button { Width = 380, Height = 226, Padding = new(20, 16, 20, 16), CornerRadius = new(14), BorderThickness = new(0), Background = Look.Ink(0x14), HorizontalContentAlignment = HorizontalAlignment.Stretch, VerticalContentAlignment = VerticalAlignment.Top, Content = new StackPanel { Children = { top, body } } };
            Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(b, $"Review by {r.Title}{(r.Meta is null ? "" : ", " + r.Meta)}"); b.Click += (_, _) => _ = Whole(r); b.PointerEntered += (_, _) => Motion.Spring(b, 1.015f); b.PointerExited += (_, _) => Motion.Spring(b, 1, 0.8f); line.Children.Add(b);
        }
        line.Margin = new(0, 4, 0, 4); reviews.Children.Add(Look.Across(line));
    }
    async Task Whole(Tile r)
    {
        var d = new ContentDialog { XamlRoot = XamlRoot, RequestedTheme = Prefs.Theme, Title = r.Title + (r.Meta is null ? "" : $", {r.Meta}"), CloseButtonText = "Close", CornerRadius = new(14), Content = new ScrollViewer { MaxHeight = 480, Padding = new(0, 0, 14, 0), Content = new TextBlock { Text = r.Blurb, FontSize = 14.5, LineHeight = 23, TextWrapping = TextWrapping.Wrap, IsTextSelectionEnabled = true } } };
        if (r.Url is not null) d.PrimaryButtonText = "Open it on " + (r.Sub ?? "TMDB");
        if (await d.ShowAsync() == ContentDialogResult.Primary) Look.Browse(r.Url);
    }

    // ---------------------------------------------------------------- buttons on the picture
    sealed record Deed(string Role, string Text, Action Go, bool Lead = false, string? Tip = null);
    List<Deed> deeds = []; long made;
    IEnumerable<Deed> Deeds(TitleData d)
    {
        var (game, music, read) = (d.Kind == "game", d.Kind == "music", d.Kind is "book" or "manga"); var h = hear ?? d.Hear ?? d.Songs.FirstOrDefault()?.Hear; var listens = h is null ? null : new Deed("hear", Sound.Now == h ? "Stop" : "Hear 30 seconds", () => Sound.Toggle(h));
        var site = d.Url is not null && Uri.TryCreate(d.Url, UriKind.Absolute, out var u) ? new Deed("site", Apps.For(u) is { } app ? "Open in " + app.Name : "Open on " + Site(u.Host), () => Look.Browse(d.Url)) : null;
        if (Person) { if (listens is not null) yield return listens; if (site is not null) yield return site; yield break; }
        if (d.Play is not null) yield return new("play", "Play", () => { if (Environment.TickCount64 - born < 1000) return; Look.Browse(d.Play); MainWindow.Now.Say($"{(d.Play.StartsWith("steam") ? "Steam" : "Epic Games")} is starting {d.Title}"); }, true);
        if (d.Mine && d.Unit is not null && d.Status is "in_progress" or "planned" or "paused" && d.Unit is not null && (d.Total == 0 || d.Done < d.Total)) yield return new("step", d.Unit == "chapters" ? $"I read chapter {d.Done + 1}" : $"I watched episode {d.Done + 1}", () => Do(new Ask { Op = "step" }), true);
        else if (d.Mine && d.Status == "planned" && !game && !music) yield return new("done", read ? "I read it" : "I watched it", () => Do(new Ask { Op = "set", Status = "completed" }, "Marked as finished"), true);
        else if (!d.Mine) yield return new("add", music ? "Save it" : game ? "Add to wishlist" : "Add to plan", () => Do(new Ask { Op = "add" }), true);
        if (!d.Mine && !music) yield return new("seen", game ? "I played it" : read ? "I read it" : "I've seen it", () => Do(new Ask { Op = "set", Status = "completed" }, "Added as finished. Rate it below if you like."));
        if (d.Videos.Count > 0) yield return new("trailer", "Trailer", () => Theatre.Open(d.Videos, d.Videos[0])); else if (d.Trailer is not null) yield return new("trailer", "Trailer", () => Look.Browse(d.Trailer));
        if (listens is not null) yield return listens;
        if (d.Mine) yield return new("heart", d.Favorite ? "\uEB52" : "\uEB51", () => Do(new Ask { Op = "set", Favorite = !d.Favorite }, d.Favorite ? "No longer a favourite" : "One of your favourites"), Tip: d.Favorite ? "Remove from favourites" : "Add to favourites");
        else if (d.Feedback == "no") yield return new("again", "Suggest it again", async () =>
        {
            if (await Engine.Post("do", new Ask { Op = "forget", Key = d.Key }) is not { Ok: true }) { MainWindow.Now.Say("That did not work. Try again."); return; }
            d.Feedback = null; Yours(true); MainWindow.Now.Say($"{d.Title} can be suggested again"); MainWindow.Now.Changed(this);
        }, Tip: "You said it is not for you");
        else yield return new("no", "Not for me", () => { var (k, name) = (d.Key, d.Title); MainWindow.Now.Back(); _ = MainWindow.Now.Never(k, name); });
        if (music && d.Url?.Contains("open.spotify.com") != true && Apps.Song(d.Find) is { } song) yield return new("find", "Find in Spotify", () => { Look.Browse(song); MainWindow.Now.Say("Looking it up in Spotify"); });
        if (site is not null) yield return site;
        yield return new("cover", "\uE8B9", Dress, Tip: "Choose another cover");
    }
    void Dress() { if (data is { } d) MainWindow.Now.Wear(new Tile { Id = id, Key = key, Kind = d.Kind, Title = d.Title, Meta = d.Meta, Poster = d.Poster, Back = d.Back }); }
    /// The same buttons only get their new words. New ones take no click for a moment, so the second click of a double click never lands on a button that has just come.
    void Top(TitleData d, bool clicked = false)
    {
        var want = Deeds(d).ToList(); var stay = hero.Buttons.Count == want.Count && want.Select(w => w.Role).SequenceEqual(deeds.Select(w => w.Role)); deeds = want;
        if (!stay) { hero.Buttons.Clear(); hero.Lead = null; listen = null; if (clicked) made = Environment.TickCount64; }
        for (var i = 0; i < want.Count; i++)
        {
            var (w, n) = (want[i], i);
            if (!stay)
            {
                var b = w.Role is "heart" or "cover" ? new Button { Style = Look.Of("Act"), Width = 42, Padding = new(0), Content = new FontIcon { FontSize = 17 } } : new Button { Style = Look.Of("Act") }; Look.Press(b);
                b.Click += (_, _) => { if (Environment.TickCount64 - made > 450 && n < deeds.Count) deeds[n].Go(); }; hero.Buttons.Add(b); if (w.Lead && hero.Lead is null) { hero.Lead = b; hero.Dress(); } if (w.Role == "hear") listen = b;
            }
            var at = (Button)hero.Buttons[i]; if (at.Content is FontIcon icon) icon.Glyph = w.Text; else if (at.Content as string != w.Text) at.Content = w.Text; if (w.Tip is not null) Called(at, w.Tip);
        }
    }
    static readonly (string Part, string Name)[] Sites = [("steam", "Steam"), ("spotify", "Spotify"), ("wikipedia", "Wikipedia"), ("themoviedb", "TMDB"), ("simkl", "Simkl"), ("anilist", "AniList"), ("myanimelist", "MyAnimeList"), ("openlibrary", "Open Library"), ("apple", "Apple Books"), ("deezer", "Deezer"), ("letterboxd", "Letterboxd"), ("imdb", "IMDb"), ("epicgames", "Epic Games"), ("tvmaze", "TVmaze"), ("igdb", "IGDB")];
    static string Site(string host) => Sites.FirstOrDefault(s => host.Contains(s.Part)).Name ?? host.Replace("www.", "");
    static void Called(FrameworkElement e, string text) { Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(e, text); ToolTipService.SetToolTip(e, text); }

    readonly SemaphoreSlim line = new(1); int waiting; bool polling;
    /// The page shows it at the click. Keeping it, and asking what is kept now, happens behind that; several clicks are done one after the other and none is lost.
    async void Do(Ask a, string? say = null)
    {
        if (data is not { } d) return;
        var (was, fresh, title) = (d.Mine_(), !d.Mine, d.Title); d.Guess(a); changes++; Yours(true);
        if (a.Op == "step") say = d.Status == "completed" && was.Status != "completed" ? $"Finished {title}. How was it? Rate it below." : a.By is > 1 ? $"Counted {a.By} episodes" : a.By is < 0 ? "Set back" : "Counted";
        if (!fresh && say is not null) MainWindow.Now.Say(say);
        waiting++; await line.WaitAsync(); Answer? got;
        try { a.Id = id; a.Key = id is null ? key : null; got = await Engine.Post("do", a); if (got is { Ok: true }) { id = got.Id ?? id; if (fresh) added = got.Uid; } } finally { line.Release(); waiting--; }
        if (got is not { Ok: true }) { changes++; data?.Own(was); Yours(); MainWindow.Now.Say(got?.Error ?? "That did not work. Try again."); if (waiting == 0) await Again(); return; }
        if (fresh) MainWindow.Now.Added(got, title, d.Kind, a.Op == "step" ? null : say, d.Key, () => { id = added = null; changes++; Lost(); _ = Again(); }, this);
        if (waiting > 0) return;                        // the last one asks
        await Again(); if (!fresh) MainWindow.Now.Changed(this); await Sent();
    }
    /// While it is on its way to your other sites, the page looks after it.
    async Task Sent()
    {
        if (polling) return; polling = true;
        for (var i = 0; i < 14 && IsLoaded && !asleep && data?.Places.Any(p => p.State == "sending") == true; i++) { await Task.Delay(900 + i * 500); await Again(); }
        polling = false;
    }

    // ---------------------------------------------------------------- yours, and the text
    static StackPanel Part(string head, params UIElement[] body) { var p = new StackPanel { Spacing = 12 }; p.Children.Add(new TextBlock { Text = head, Style = Look.Of("Head") }); foreach (var b in body) p.Children.Add(b); return p; }
    OwnView? own; StackPanel? about, story; string told = "";
    void Left(TitleData d)
    {
        if (d.Statuses.Count > 1) { own ??= new(d, Do, () => Prefs.Accent); own.Show(d); }
        var tells = string.Join('|', d.Genres.Select(g => g.Label).Concat([d.Text, d.Themes, d.Story]));
        if (tells != told)
        {
            told = tells; about = story = null;
            if (!string.IsNullOrEmpty(d.Text) || d.Genres.Count > 0)
            {
                about = Part(Person ? d.Kind == "album" ? "About this album" : "Life and work" : "About");
                if (d.Genres.Count > 0) { var g = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 }; foreach (var x in d.Genres) { var b = Look.Button(x.Label, "Small", () => MainWindow.Now.List(x.Value)); ToolTipService.SetToolTip(b, "Everything in " + x.Label); g.Children.Add(b); } about.Children.Add(g); }
                if (!string.IsNullOrEmpty(d.Text)) about.Children.Add(Long(d.Text, 6));
                if (!string.IsNullOrEmpty(d.Themes)) about.Children.Add(new TextBlock { Text = "Themes: " + d.Themes, Style = Look.Of("Soft"), MaxWidth = 760, HorizontalAlignment = HorizontalAlignment.Left });
            }
            if (!string.IsNullOrEmpty(d.Story)) story = Part(d.StoryTitle ?? "In more detail", Long(d.Story, 5));
        }
        if (d.Mine) { if (notes is null) MakeNotes(); if (!unsaved && notes!.Text != d.Notes) { notes.Text = d.Notes; unsaved = false; } }
        Merge.Parts(left, d.Statuses.Count > 1 ? own : null, about, story, d.Mine ? frame : null); foreach (var part in left.Children) part.CanBeScrollAnchor = true;
    }
    /// Text that opens when there is more of it than fits.
    readonly HashSet<string> opened = [];
    StackPanel Long(string text, int lines)
    {
        var t = new TextBlock { Text = text, FontSize = 15.5, LineHeight = 25, TextWrapping = TextWrapping.Wrap, TextTrimming = TextTrimming.WordEllipsis, MaxLines = opened.Contains(text) ? 0 : lines, Opacity = 0.9, IsTextSelectionEnabled = true }; var p = new StackPanel { MaxWidth = 760, HorizontalAlignment = HorizontalAlignment.Left, Spacing = 8, Children = { t } };
        var b = Look.Button(opened.Contains(text) ? "Show less" : "Read more", "Small", () => { }); b.HorizontalAlignment = HorizontalAlignment.Left; b.Visibility = opened.Contains(text) ? Visibility.Visible : Visibility.Collapsed; p.Children.Add(b);
        t.IsTextTrimmedChanged += (_, _) => { if (t.IsTextTrimmed) b.Visibility = Visibility.Visible; };
        b.Click += (_, _) => Look.Grow(b, () => { if (opened.Add(text)) { t.MaxLines = 0; b.Content = "Show less"; Motion.FadeIn(t); } else { opened.Remove(text); t.MaxLines = lines; b.Content = "Read more"; } }); return p;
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
                g.Children.Add(new FontIcon { Glyph = there ? "\uE73E" : p.State == "failed" ? "\uE783" : p.State == "sending" ? "\uE895" : p.State == "waiting" ? "\uE823" : "\uE710", FontSize = 14, Opacity = there ? 1 : 0.65, VerticalAlignment = VerticalAlignment.Top, Margin = new(0, 4, 0, 0), Foreground = there ? Prefs.Brush : Look.Ink(0xFF) });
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
                var (was, name) = (id, d.Title); var a = await Engine.Post("do", new Ask { Op = "remove", Id = was });
                if (a is not { Ok: true }) { MainWindow.Now.Say(a?.Error ?? "That did not work. Try again."); return; }
                changes++; d.Own(new()); Lost(); MainWindow.Now.Say(a.Hidden ? $"{name} is hidden here. Nothing changed on the other sites." : $"{name} is removed", a.Hidden ? async () => { await Engine.Post("do", new Ask { Op = "restore", Id = was }); MainWindow.Now.Changed(); } : null);
                MainWindow.Now.Changed(this); MainWindow.Now.Back();
            });
            b.HorizontalAlignment = HorizontalAlignment.Left; footRight.Children.Add(b);
        }
    }

    // One box for as long as the page is open: what you are typing survives a refresh, and is saved when you pause, leave or close.
    TextBox? notes; StackPanel? frame; bool unsaved, moving, wrote; readonly DispatcherTimer pause = new() { Interval = TimeSpan.FromSeconds(1.2) };
    void MakeNotes()
    {
        notes = new TextBox { Text = data!.Notes, PlaceholderText = "Only you see this", AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, MinHeight = 84, FontSize = 15, Padding = new(16, 12, 16, 12), CornerRadius = new(14), Background = Look.Ink(0x14) };
        var room = new Grid(); room.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star), MaxWidth = 760 }); room.Children.Add(notes);      // not wider than one reads, and starting where its heading starts
        frame = Part("Your notes", room);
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
        if (p.State is "off" or "failed" or "waiting" || p.Button == "Send")
        {
            if (p.State == "off" && !await MainWindow.Now.Sure($"Send your changes to {p.Site}?", $"From now on, titles you add, rate or finish here are also changed on your {p.Site} account. Nothing is ever deleted there. You can switch this off in Settings, under Accounts.", "Turn on")) return;
            await Engine.Post("send", new Ask { Id = id, Service = p.State == "off" ? p.Key : null }); await Again(); await Sent(); return;
        }
        Look.Browse(p.Url); await Engine.Post("opened", new Ask { Id = id, Service = p.Key }); await Again();
    }

    /// The buttons are made anew after every change. The keyboard stays where it was, and so does the page: nothing here scrolls it.
    void Hold(Action remake)
    {
        var at = Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(XamlRoot) as Control; UIElement[] parts = [hero, songs, eps, left, right, reviews, foot];
        var (part, nth) = (-1, -1); var how = at?.FocusState ?? FocusState.Programmatic;
        for (var i = 0; i < parts.Length && at is not null && nth < 0; i++) { nth = Stops(parts[i]).IndexOf(at); part = i; }
        var writing = notes is not null && ReferenceEquals(at, notes); var caret = notes?.SelectionStart ?? 0; var home = at?.Parent as Panel; var place = at is null ? -1 : home?.Children.IndexOf(at) ?? -1;
        var me = ++holds; moving = true; scroll.BringIntoViewOnFocusChange = false; remake();
        if (writing) { UpdateLayout(); notes!.Focus(how); notes.SelectionStart = caret; }
        DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => { if (me == holds) { moving = false; scroll.BringIntoViewOnFocusChange = true; } });
        if (writing || nth < 0 && !landing || at is not null && nth >= 0 && Stops(parts[part]).Contains(at)) return;       // it is still there
        UpdateLayout(); var now = Stops(parts[Math.Max(0, nth < 0 ? 0 : part)]);
        if (nth >= 0 && home is { IsLoaded: true } && home.Children.OfType<Microsoft.UI.Xaml.Controls.Primitives.ButtonBase>().Any() && now.IndexOf((home.Children[Math.Clamp(place, 0, home.Children.Count - 1)] as Control)!) is >= 0 and var same) nth = same;      // the same place in the same line of buttons
        if (now.Count > 0) { now[Math.Clamp(nth, 0, now.Count - 1)].Focus(how == FocusState.Unfocused || landing ? FocusState.Programmatic : how); landing = false; }
    }
    static List<Control> Stops(DependencyObject top)
    {
        var all = new List<Control>();
        void Walk(DependencyObject o) { for (var i = 0; i < VisualTreeHelper.GetChildrenCount(o); i++) { var c = VisualTreeHelper.GetChild(o, i); if (c is Microsoft.UI.Xaml.Controls.Primitives.ButtonBase { IsTabStop: true, Visibility: Visibility.Visible } b) all.Add(b); else Walk(c); } }
        Walk(top); return all;
    }
    bool landing; int holds;
    public void Land() { if (hero.Buttons.FirstOrDefault() is Control c) c.Focus(FocusState.Programmatic); else landing = true; }
    public void Sleep() { if (asleep) return; asleep = true; wasAt = scroll.VerticalOffset; Sound.Stop(); hero.Sleep(); eps.Sleep(); feats.Sleep(); early.ItemsSource = rows.ItemsSource = late.ItemsSource = null; }
    public async void Wake()
    {
        if (!asleep) return;
        asleep = false; if (data is { } was) Shelves(was); early.ItemsSource = first; rows.ItemsSource = people; late.ItemsSource = near; eps.Wake(); feats.Wake(); UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); await hero.Wake(null);
        if (data is { } d) { Hold(() => { Left(d); Right(d); Foot(d); Sides(); }); Shelves(d); }
    }
}
