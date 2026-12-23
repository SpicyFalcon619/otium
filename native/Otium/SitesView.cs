using System.Collections.ObjectModel;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// Update my sites. What you rate and mark here goes to the others: some take it by themselves, Letterboxd takes a file, IMDb takes one click for each title.
public sealed partial class SitesView : UserControl, IScreen
{
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly StackPanel all = new() { Spacing = 0 }, senders = new() { Margin = new(56, 26, 56, 0) }, letterboxd = new() { Margin = new(56, 44, 56, 0), Spacing = 16 }, imdb = new() { Margin = new(56, 44, 56, 0), Spacing = 16 };
    readonly TextBlock message = new() { FontSize = 16, Margin = new(56, 30, 56, 0), TextWrapping = TextWrapping.Wrap, Opacity = 0.8, HorizontalAlignment = HorizontalAlignment.Left }, ofLetterboxd = Soft(""), ofImdb = Soft("");
    readonly Grid parcels = new() { ColumnSpacing = 16, RowSpacing = 14 }; readonly Button connect; readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, Layout = new Shelving(), Margin = new(0, 30, 0, 0) }; readonly ObservableCollection<Row> lines = [];
    readonly DispatcherTimer poll = new() { Interval = TimeSpan.FromSeconds(1.5) };
    OutboxData? data; bool asleep; double wasAt; int asked;
    public Color Ground => Prefs.Room;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    // the title that IMDb is asked for next
    readonly Grid card = new() { ColumnSpacing = 28, CornerRadius = new(14), Padding = new(24), Background = Look.Ink(0x12), HorizontalAlignment = HorizontalAlignment.Stretch }, cover = new() { Width = 148, Height = 222, CornerRadius = new(8), Background = Look.Ink(0x16), VerticalAlignment = VerticalAlignment.Top };
    readonly Image face = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly TextBlock place = Soft(""), name = new() { FontFamily = Look.Poster, FontSize = 40, LineHeight = 42, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis }, meta = Soft(""), task = new() { FontSize = 20, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, Foreground = Prefs.Brush, TextWrapping = TextWrapping.Wrap }, seen = Soft("");
    readonly Button go, done, skip; readonly StackPanel choice = new() { Orientation = Orientation.Horizontal, Spacing = 6 }; readonly RadioButton stars, plan;
    readonly HashSet<string> later = []; Tile? now; bool opened; string show = "films";

    static TextBlock Soft(string t) => new() { Text = t, Style = Look.Of("Soft") };
    static TextBlock Head(string t) => new() { Text = t, Style = Look.Of("Head") };
    static StackPanel Line(params UIElement[] of) { var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 }; foreach (var e in of) p.Children.Add(e); return p; }

    public SitesView()
    {
        connect = Look.Button("Open accounts", "Act", MainWindow.Now.Accounts); connect.Margin = new(56, 18, 56, 0); connect.HorizontalAlignment = HorizontalAlignment.Left;
        go = Look.Button("Open on IMDb", "Lead", Go); done = Look.Button("Done", "Act", () => Done(false)); skip = Look.Button("Skip", "Act", Skip); go.MinWidth = 178;
        stars = new() { Style = Look.Of("Pill"), GroupName = "imdb" + GetHashCode(), IsChecked = true }; plan = new() { Style = Look.Of("Pill"), GroupName = "imdb" + GetHashCode() };
        stars.Click += (_, _) => Turn("films"); plan.Click += (_, _) => Turn("watch"); choice.Children.Add(stars); choice.Children.Add(plan);

        card.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); card.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); cover.Children.Add(face);
        var words = new StackPanel { Spacing = 6, VerticalAlignment = VerticalAlignment.Center, Children = { place, name, meta, new Border { Height = 4 }, task, seen, new Border { Height = 8 }, Look.Across(Line(go, done, skip)) } }; Grid.SetColumn(words, 1); card.Children.Add(cover); card.Children.Add(words);
        letterboxd.Children.Add(Title("Letterboxd", ofLetterboxd)); letterboxd.Children.Add(parcels); imdb.Children.Add(Title("IMDb", ofImdb)); imdb.Children.Add(choice); imdb.Children.Add(card);

        var top = new StackPanel { Margin = new(56, 62, 56, 0), Spacing = 8, Children = { new TextBlock { Text = "Update my sites", FontFamily = Look.Poster, FontSize = 54 }, new TextBlock { Text = "What you rate and mark here, brought to your other sites. Some take it by themselves. The others need a moment of yours.", Style = Look.Of("Soft"), FontSize = 15 } } };
        foreach (var e in new UIElement[] { top, message, connect, senders, letterboxd, imdb, rows, new Border { Height = 40 } }) all.Children.Add(e); foreach (var e in new UIElement[] { connect, letterboxd, imdb }) Look.Show(e, false);
        rows.ItemsSource = lines; scroll.Content = all; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } }; scroll.ViewChanged += (_, _) => Moved?.Invoke();
        SizeChanged += (_, e) => { var small = e.NewSize.Width < 900; (cover.Width, cover.Height) = small ? (112, 168) : (148, 222); Side(); };
        poll.Tick += (_, _) => _ = Load(true); Unloaded += (_, _) => poll.Stop(); _ = Load();
    }
    /// The site's name, how old the list is that was compared, and the way to a newer one.
    static UIElement Title(string site, TextBlock of)
    {
        of.VerticalAlignment = VerticalAlignment.Center; var newer = Look.Button("Get a newer one", "Link", MainWindow.Now.Accounts); AutomationProperties.SetName(newer, $"Get a newer list from {site}"); newer.VerticalAlignment = VerticalAlignment.Center;
        return new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { Head(site), new Border { Child = of, Padding = new(4, 3, 0, 0) }, newer } };
    }

    /// The two files stand beside each other when there is room for both.
    void Side()
    {
        var n = parcels.Children.Count; var beside = n > 1 && ActualWidth >= 1280; parcels.ColumnDefinitions.Clear(); parcels.RowDefinitions.Clear();
        for (var i = 0; i < n; i++) { if (beside) parcels.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); else parcels.RowDefinitions.Add(new() { Height = GridLength.Auto }); var e = (FrameworkElement)parcels.Children[i]; Grid.SetColumn(e, beside ? i : 0); Grid.SetRow(e, beside ? 0 : i); }
    }

    async Task Load(bool again = false)
    {
        var me = ++asked; var d = await Engine.Get("outbox?show=" + show, Wire.Default.OutboxData); if (me != asked) return;
        if (d is not { Error: null }) { if (data is null) message.Text = "The app's engine did not answer. Close the app and open it again."; return; }
        data = d; if (asleep) return; if (d.Show != "") show = d.Show; if (d.Trying && IsLoaded) poll.Start(); else poll.Stop();
        // Asked again every moment while something is being sent: what says the same stays, and so does the keyboard on it.
        var stamp = System.Text.Json.JsonSerializer.Serialize(d, Wire.Default.OutboxData); if (again && stamp == drawn) return; drawn = stamp;
        var none = d.Sends.Count == 0 && !d.HasImdb && !d.HasLetterboxd; Look.Put(message, none ? "Connect IMDb, Letterboxd or Simkl, and this page keeps them up to date with what you do here." : null); Look.Show(connect, none);
        Senders(d); Parcels(d); Cards(d);
    }
    string drawn = "";

    /* ------------------------------------------------ the sites that take it by themselves */
    void Senders(OutboxData d)
    {
        senders.Children.Clear(); Look.Show(senders, d.Sends.Count > 0);
        foreach (var s in d.Sends)
        {
            var g = new Grid { ColumnSpacing = 20, MinHeight = 74, Padding = new(0, 14, 0, 14) }; foreach (var w in new[] { GridLength.Auto, new(130), new(1, GridUnitType.Star), GridLength.Auto }) g.ColumnDefinitions.Add(new() { Width = w });
            var dot = new Border { Width = 10, Height = 10, CornerRadius = new(5), VerticalAlignment = VerticalAlignment.Center, Background = s.State switch { "ok" => Tone(120, 214, 150), "off" => Look.Ink(0x40), _ => Tone(240, 170, 90) } }; static SolidColorBrush Tone(byte r, byte g, byte b) => new(Prefs.On(Color.FromArgb(255, r, g, b)));
            var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Spacing = 3, Children = { new TextBlock { Text = s.Line, FontSize = 14.5, TextWrapping = TextWrapping.Wrap } } }; if (s.Titles.Count > 0) words.Children.Add(Soft(string.Join(", ", s.Titles) + (s.Count > s.Titles.Count ? $" and {s.Count - s.Titles.Count} more" : "")));
            var title = Head(s.Name); title.VerticalAlignment = VerticalAlignment.Center; Grid.SetColumn(title, 1); Grid.SetColumn(words, 2); foreach (var e in new FrameworkElement[] { dot, title, words }) g.Children.Add(e);
            if (s.State != "ok")
            {
                var b = s.State == "off" ? Look.Button("Switch it on", "Small", MainWindow.Now.Accounts) : s.State == "failed" ? Look.Button("Open accounts", "Small", MainWindow.Now.Accounts) : Look.Button(d.Trying ? "Trying" : "Try now", "Small", Retry);
                b.IsEnabled = !(d.Trying && s.State == "waiting"); AutomationProperties.SetName(b, $"{b.Content}: {s.Name}"); b.VerticalAlignment = VerticalAlignment.Center; Grid.SetColumn(b, 3); g.Children.Add(b);
            }
            if (senders.Children.Count > 0) senders.Children.Add(new Border { Height = 1, Background = Look.Ink(0x16) }); senders.Children.Add(g);
        }
    }
    async void Retry() { await Engine.Post("outbox", new Ask { Op = "retry" }); await Load(); }

    /* ------------------------------------------------ Letterboxd: one file for everything */
    void Parcels(OutboxData d)
    {
        Look.Show(letterboxd, d.HasLetterboxd); ofLetterboxd.Text = d.Letterboxd; parcels.Children.Clear();
        if (d.HasLetterboxd && d.Files.Count == 0) parcels.Children.Add(Soft("Letterboxd has everything. New ratings and films appear here."));
        foreach (var f in d.Files)
        {
            var films = f.Kind == "films"; var n = f.Made ? f.Inside : f.Count;
            var g = new Grid { ColumnSpacing = 28, CornerRadius = new(14), Padding = new(24, 20, 24, 22), Background = Look.Ink(0x12) }; g.ColumnDefinitions.Add(new() { Width = new(92) }); g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) });
            var big = Look.Caps(n.ToString("N0"), 60); big.VerticalAlignment = VerticalAlignment.Top; big.HorizontalAlignment = HorizontalAlignment.Left; g.Children.Add(big);
            var p = new StackPanel { Spacing = 12, Margin = new(0, 8, 0, 0), VerticalAlignment = VerticalAlignment.Top }; Grid.SetColumn(p, 1); g.Children.Add(p);
            p.Children.Add(new TextBlock { Text = (films, n == 1) switch { (true, true) => "film you have seen or rated", (true, _) => "films you have seen or rated", (_, true) => "film for your watchlist", _ => "films for your watchlist" }, FontSize = 17, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap });
            if (!f.Made)
            {
                p.Children.Add(Soft("The app writes them into one file, shows it to you, and opens the right page on Letterboxd."));
                var b = Look.Button("Make the file", "Lead", () => Make(f)); AutomationProperties.SetName(b, films ? "Make the file of films" : "Make the file for the watchlist"); p.Children.Add(Look.Across(Line(b)));
            }
            else
            {
                var steps = new Grid { ColumnSpacing = 14, RowSpacing = 10 }; foreach (var w in new[] { new GridLength(18), new(1, GridUnitType.Star), GridLength.Auto }) steps.ColumnDefinitions.Add(new() { Width = w }); var k = 0;
                void Step(string text, string? label = null, Action? act = null) { steps.RowDefinitions.Add(new() { Height = GridLength.Auto }); var no = Look.Caps((k + 1).ToString(), 20); no.Opacity = 0.7; var t = new TextBlock { Text = text, FontSize = 15, TextWrapping = TextWrapping.Wrap, VerticalAlignment = VerticalAlignment.Center }; Grid.SetColumn(t, 1); Grid.SetRow(no, k); Grid.SetRow(t, k); steps.Children.Add(no); steps.Children.Add(t); if (act is not null) { var b = Look.Button(label!, "Small", act); AutomationProperties.SetName(b, $"{label}: {f.Name}"); b.VerticalAlignment = VerticalAlignment.Center; b.HorizontalAlignment = HorizontalAlignment.Stretch; Grid.SetColumn(b, 2); Grid.SetRow(b, k); steps.Children.Add(b); } k++; }
                Step(films ? "Open the import page on Letterboxd." : "Open your watchlist on Letterboxd and choose Import there. The general import page would mark them as watched.", "Open the page", () => Look.Browse(f.Url));
                Step($"Give it the file {f.Name}.", "Show the file", () => Look.Folder(f.Path, true)); Step("Look over what Letterboxd found, and confirm.");
                p.Children.Add(steps); var b = Look.Button("It is imported", "Lead", () => Imported(f)); AutomationProperties.SetName(b, $"It is imported: {f.Name}"); var anew = Look.Button(f.Extra > 0 ? $"Make it again with {f.Extra} more" : "Make it again", "Act", () => Make(f)); p.Children.Add(Look.Across(Line(b, anew)));
            }
            parcels.Children.Add(g);
        }
        Side();
    }
    async void Make(Parcel f)
    {
        var a = await Engine.Post("outbox", new Ask { Op = "file", Kind = f.Kind }); if (a is not { Ok: true, Path: { } path }) { Sorry(a); return; }
        Look.Folder(path, true); Look.Browse(a.Url); await Load();
    }
    async void Imported(Parcel f)
    {
        var a = await Engine.Post("outbox", new Ask { Op = "imported", Kind = f.Kind }); if (a is not { Ok: true }) { Sorry(a); return; }
        MainWindow.Now.Say(f.Inside == 1 ? "One film is ticked off" : $"{f.Inside:N0} films are ticked off", async () => { await Engine.Post("outbox", new Ask { Op = "again", Kind = f.Kind }); await Load(); }); await Load();
    }
    static void Sorry(Answer? a) => MainWindow.Now.Say(a?.Error is { Length: > 0 } e ? char.ToUpper(e[0]) + e[1..] : "That did not work. Try again.");

    /* ------------------------------------------------ IMDb: one title after the other */
    static string Ref(Tile t) => t.Id ?? t.Title;
    List<Tile> Order() => data is null ? [] : [.. data.Cards.OrderBy(c => later.Contains(Ref(c)))];        // a stable order: what you skipped comes last
    void Cards(OutboxData d)
    {
        Look.Show(imdb, d.HasImdb); ofImdb.Text = d.Imdb; stars.Content = $"Ratings  {d.Rate:N0}"; plan.Content = $"Watchlist  {d.Watch:N0}"; stars.IsChecked = show == "films"; plan.IsChecked = show == "watch"; Look.Show(choice, d.Rate > 0 && d.Watch > 0); Deal();
    }
    void Deal()
    {
        var o = Order(); var next = o.FirstOrDefault(); var other = next is null || now is null || Ref(next) != Ref(now); if (other) opened = false; now = next;
        if (now is not { } t)
        {
            (place.Text, name.Text) = ("", "Nothing left to do"); Look.Put(meta, "IMDb has everything you rated here. New ratings appear by themselves."); foreach (var e in new UIElement[] { place, task, seen, go, done, skip, cover }) Look.Show(e, false); Merge.Rows(lines, []); return;
        }
        foreach (var e in new UIElement[] { place, task, go, done, cover }) Look.Show(e, true); Look.Show(skip, o.Count > 1);
        place.Text = o.Count == 1 ? "The last one" : $"{o.Count:N0} to go"; name.Text = t.Title; Look.Put(meta, t.Meta); task.Text = t.Sub ?? ""; Look.Put(seen, t.Why); go.Content = !opened ? "Open on IMDb" : o.Count > 1 ? "Done, open the next" : "Done"; Look.Show(done, !opened || o.Count > 1);
        if (other) { face.Source = null; _ = Paint(t); Motion.Enter(name, 0, 10, 0, 240); }
        Merge.Rows(lines, o.Count > 1 ? [new Row { Title = "After that", Shape = "tall", Tiles = [.. o.Skip(1).Take(24)] }.Ready()] : []);
    }
    async Task Paint(Tile t) { var pic = await Art.Load(t.Poster, 296, () => now == t && !asleep); if (now != t || asleep) return; face.Source = pic; Motion.FadeIn(face); }
    void Open() { if (now is not { } t) return; Look.Browse(t.Url); opened = true; _ = Engine.Post("opened", new Ask { Id = t.Id, Service = "imdb" }); Deal(); }
    void Go() { if (opened) Done(true); else Open(); }
    async void Done(bool on)
    {
        if (now is not { } t || data is not { } d) return; d.Cards.Remove(t); if (show == "watch") d.Watch--; else d.Rate--; var last = d.Cards.Count == 0; Cards(d); if (on && !last) Open(); else go.Focus(FocusState.Programmatic);
        var a = await Engine.Post("outbox", new Ask { Op = "done", Service = "imdb", Id = t.Id }); if (a is not { Ok: true }) { Sorry(a); await Load(); return; }
        MainWindow.Now.Say($"{t.Title} is ticked off", async () => { await Engine.Post("outbox", new Ask { Op = "undone", Service = "imdb", Id = t.Id }); later.Remove(Ref(t)); await Load(); }); if (last) await Load();
    }
    void Skip() { if (now is not { } t || data is not { } d) return; later.Remove(Ref(t)); later.Add(Ref(t)); d.Cards.Remove(t); d.Cards.Add(t); Deal(); }
    void Turn(string to) { if (show == to) return; show = to; _ = Load(); }

    public Task Fresh() => Load();
    public void Land() { if (go.Visibility == Visibility.Visible && data?.Files.Count == 0) go.Focus(FocusState.Programmatic); }
    public void Sleep() { if (asleep) return; asleep = true; asked++; poll.Stop(); wasAt = scroll.VerticalOffset; face.Source = null; rows.ItemsSource = null; }
    public void Wake() { if (!asleep) return; asleep = false; rows.ItemsSource = lines; if (now is { } t) _ = Paint(t); UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); _ = Load(); }
}
