using Microsoft.UI.Text;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.UI;

namespace Otium;

/// Every season and every episode of a series, or the volumes of a manga: choose one, read about it, tick it off, or see how the whole run was rated.
public sealed partial class EpisodesView : UserControl
{
    readonly StackPanel all = new() { Spacing = 0, Margin = new(0, 8, 0, 34) }, seasons = new() { Orientation = Orientation.Horizontal, Spacing = 8 }, words = new() { VerticalAlignment = VerticalAlignment.Center }, acts = new() { Orientation = Orientation.Horizontal, Spacing = 10, Margin = new(0, 18, 0, 0) };
    readonly TextBlock head = new() { Style = Look.Of("Head"), VerticalAlignment = VerticalAlignment.Center }, line = new() { FontSize = 13, Opacity = 0.66, VerticalAlignment = VerticalAlignment.Center, Margin = new(12, 4, 12, 0), TextTrimming = TextTrimming.CharacterEllipsis };
    readonly TextBlock number = new() { FontSize = 14, FontWeight = FontWeights.SemiBold }, title = new() { FontFamily = Look.Poster, FontSize = 40, LineHeight = 40, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new(0, 4, 0, 6) };
    readonly TextBlock facts = new() { FontSize = 14, Opacity = 0.82, TextWrapping = TextWrapping.Wrap }, text = new() { FontSize = 15, LineHeight = 23, TextWrapping = TextWrapping.Wrap, MaxLines = 6, TextTrimming = TextTrimming.CharacterEllipsis, Opacity = 0.9, Margin = new(0, 10, 0, 0) }, crew = new() { FontSize = 13, Opacity = 0.66, TextWrapping = TextWrapping.Wrap, Margin = new(0, 10, 0, 0) };
    readonly Grid stage = new() { ColumnSpacing = 34, Margin = new(56, 18, 56, 20) }, frame = new() { CornerRadius = new(12), Background = Look.Ink(0x14) }, map = new() { Margin = new(56, 20, 56, 8) };
    readonly Image still = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly TextBlock big = new() { FontFamily = Look.Poster, FontSize = 150, Opacity = 0.16, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly ItemsRepeater strip = new() { ItemTemplate = Look.TileT, Margin = new(56, 12, 56, 0), HorizontalCacheLength = 0.5, Layout = new StackLayout { Orientation = Orientation.Horizontal, Spacing = 16 } };
    readonly ScrollViewer run = new() { HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly StackPanel browse = new();
    readonly Func<TitleData?> of; readonly Action<Ask, string?> act; readonly Func<Color> accent;
    EpisodeData? data; Part? part; Episode? now; List<Tile> tiles = []; bool asleep, mapped; int turn;
    static bool hide = Keep.Read("spoilers");

    public EpisodesView(Func<TitleData?> of, Action<Ask, string?> act, Func<Color> accent)
    {
        (this.of, this.act, this.accent) = (of, act, accent); Visibility = Visibility.Collapsed;
        var top = new Grid { Margin = new(56, 0, 56, 0), MinHeight = 34 }; top.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); top.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); top.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        Grid.SetColumn(line, 1); Grid.SetColumn(tools, 2); top.Children.Add(head); top.Children.Add(line); top.Children.Add(tools);
        stage.ColumnDefinitions.Add(new() { Width = new(1.15, GridUnitType.Star), MaxWidth = 720 }); stage.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star), MaxWidth = 720 });
        frame.Children.Add(big); frame.Children.Add(still); stage.Children.Add(frame);
        foreach (var x in new UIElement[] { number, title, facts, text, crew, acts }) words.Children.Add(x);
        Grid.SetColumn(words, 1); stage.Children.Add(words);
        run.Content = strip; browse.Children.Add(stage); browse.Children.Add(run);
        var pills = new ScrollViewer { Content = seasons, Margin = new(56, 14, 56, 0), HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
        all.Children.Add(top); all.Children.Add(pills); all.Children.Add(browse); all.Children.Add(map); Content = all; map.Visibility = Visibility.Collapsed;
        strip.ElementPrepared += Look.Ready; strip.ElementClearing += Look.Gone;
        stage.SizeChanged += (_, e) => Size(e.NewSize.Width);
    }
    readonly StackPanel tools = new() { Orientation = Orientation.Horizontal, Spacing = 8 };

    void Size(double w)                                 // the picture keeps its shape; a narrow window puts the words under it
    {
        var tall = data?.Tall == true; var narrow = w < 760; Grid.SetColumn(words, narrow ? 0 : 1); Grid.SetRow(words, narrow ? 1 : 0); Grid.SetColumnSpan(frame, narrow ? 2 : 1); Grid.SetColumnSpan(words, narrow ? 2 : 1);
        if (stage.RowDefinitions.Count == 0) { stage.RowDefinitions.Add(new() { Height = GridLength.Auto }); stage.RowDefinitions.Add(new() { Height = GridLength.Auto }); stage.RowSpacing = 18; }
        stage.ColumnDefinitions[0].Width = tall && !narrow ? new(260) : new(1.15, GridUnitType.Star);
        var room = tall ? 260 : Math.Min(720, narrow ? w : (w - 34) * 1.15 / 2.15);
        frame.Width = tall ? 260 : double.NaN; frame.HorizontalAlignment = tall ? HorizontalAlignment.Left : HorizontalAlignment.Stretch; frame.Height = tall ? 390 : Math.Round(room * 9 / 16);
    }

    int Done => of()?.Done ?? 0;
    bool Seen(Episode e) => e.At > 0 && (of() is { Mine: true } d && (e.At <= d.Done || d.Status == "completed" && e.Out));

    public async Task Load(string key)
    {
        for (var go = 0; go < 2; go++)
        {
            var got = await Engine.Get("episodes?key=" + Uri.EscapeDataString(key), Wire.Default.EpisodeData);
            if (asleep) return;
            if (got is { Error: null }) { if (got.Parts.Count > 0) Fill(got); return; }
            await Task.Delay(4000);
        }
    }
    void Fill(EpisodeData d)
    {
        data = d; Visibility = Visibility.Visible; head.Text = d.Tall ? "Volumes" : "Episodes"; Motion.Enter(this, 0, 26);
        tools.Children.Clear();
        if (d.Rated >= 6)
            foreach (var (label, on) in new[] { ("Browse", false), ("Ratings map", true) })
            {
                var b = new RadioButton { Content = label, Style = Look.Of("Pill"), GroupName = "epv" + GetHashCode(), IsChecked = on == mapped };
                b.Checked += (_, _) => { mapped = on; Look.Show(browse, !on); Look.Show(map, on); Look.Show(seasons, !on); if (on) Map(); Motion.Enter(on ? map : browse, on ? 40 : -40, 0, 0, 380); }; tools.Children.Add(b);
            }
        if (!d.Tall)
        {
            var eye = new Button { Style = Look.Of("Icon"), Width = 34, Height = 34, CornerRadius = new(17), FontSize = 14 }; void Face() { eye.Content = hide ? "\uED1A" : "\uE7B3"; Called(eye, hide ? "Spoilers are hidden. Show everything" : "Hide pictures and text of episodes you have not seen"); }
            Face(); eye.Click += (_, _) => { hide = !hide; Keep.Write("spoilers", hide); Face(); if (part is { } p) Season(p, now, false); }; tools.Children.Add(eye);
        }
        // Where you are: the first episode you have not seen, or the start.
        var next = d.Parts.Where(p => !p.Extra).SelectMany(p => p.Eps.Select(e => (p, e))).FirstOrDefault(x => x.e.At > Done && x.e.Out && of()?.Status != "completed");
        Pills(); Season(next.p ?? d.Parts.FirstOrDefault(p => !p.Extra) ?? d.Parts[0], next.e, true); Line();
    }
    static void Called(FrameworkElement e, string t) { Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(e, t); ToolTipService.SetToolTip(e, t); }
    void Pills()
    {
        seasons.Children.Clear(); if (data is null || data.Parts.Count < 2) { Look.Show(seasons, false); return; }
        foreach (var p in data.Parts)
        {
            var over = !p.Extra && p.Eps.Count > 0 && p.Eps.All(Seen);
            var c = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 7 }; if (over) c.Children.Add(new FontIcon { Glyph = "\uE73E", FontSize = 11 }); c.Children.Add(new TextBlock { Text = p.Label });
            var b = new RadioButton { Content = c, Style = Look.Of("Pill"), GroupName = "season" + GetHashCode(), IsChecked = p == part }; Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(b, p.Label + (over ? ", all seen" : ""));
            b.Checked += (_, _) => { if (part != p) Season(p, null, true); }; seasons.Children.Add(b);
        }
    }
    /// How far you are, and when you would be through.
    void Line()
    {
        if (data is null) return;
        var real = data.Parts.Where(p => !p.Extra).SelectMany(p => p.Eps).ToList(); var said = new List<string>();
        if (data.Tall) said.Add($"{data.Parts.Sum(p => p.Eps.Count)} volumes, from {data.Source}");
        else
        {
            var left = real.Where(e => e.Out && !Seen(e)).ToList(); var hours = left.Sum(e => e.Mins) / 60;
            if (of()?.Mine == true && left.Count > 0 && left.Count < real.Count)
                said.Add($"{left.Count} to go" + (hours >= 1 ? $", about {hours:0} {(hours < 1.5 ? "hour" : "hours")}" : "") + (left.Count > 2 ? $". One a night and you finish on {DateTime.Today.AddDays(left.Count - 1):d MMMM}" : ""));
            else if (left.Count == 0 && real.Any(e => e.Out)) said.Add("You have seen everything that is out");
            else said.Add($"{real.Count} episodes" + (hours >= 1 ? $", about {hours:0} hours" : ""));
            if (real.FirstOrDefault(e => !e.Out && !string.IsNullOrEmpty(e.When)) is { } soon) said.Add($"next one {soon.When}");
        }
        line.Text = string.Join(". ", said) + ".";
    }

    void Season(Part p, Episode? start, bool move)
    {
        var from = data!.Parts.IndexOf(part!); var to = data.Parts.IndexOf(p); part = p;
        foreach (var (b, i) in seasons.Children.Cast<RadioButton>().Select((b, i) => (b, i))) b.IsChecked = i == to;
        tiles = [.. p.Eps.Select(e => new Tile
        {
            Shape = data.Tall ? "tall" : "episode", Title = Veil(e) ? $"Episode {e.N}" : e.Title, Next = e.N, Mine = Seen(e), Progress = 0, Kind = "episode",
            Sub = string.Join(", ", new[] { e.Score > 0 ? $"{e.Score:0.0}" : null, e.When, e.Mins > 0 && e.Out ? $"{e.Mins:0} min" : null }.Where(s => !string.IsNullOrEmpty(s)).Take(3)),
            Wide = Veil(e) ? null : e.Still, Poster = data.Tall ? e.Still : null, Shown = !move, Do = _ => Pick(e, true)
        })];
        run.Height = Tile.Tall(data.Tall ? "tall" : "episode") + 50 + 22; if (!asleep) strip.ItemsSource = tiles;
        if (move && from >= 0 && from != to) Motion.Enter(strip, to > from ? 90 : -90, 0, 0, 420);
        var first = start ?? p.Eps.FirstOrDefault(e => !Seen(e) && e.Out) ?? p.Eps.FirstOrDefault();
        if (first is not null) { Pick(first, move && from >= 0); var at = p.Eps.IndexOf(first); DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => run.ChangeView(Math.Max(0, at * (Tile.Broad(data.Tall ? "tall" : "episode") + 16) - 40), null, null, true)); }
    }
    bool Veil(Episode e) => hide && !Seen(e) && data?.Tall != true;

    async void Pick(Episode e, bool move)
    {
        now = e; var me = ++turn; var veil = Veil(e);
        for (var i = 0; i < tiles.Count; i++) tiles[i].Chosen = part!.Eps[i] == e;
        var tint = new SolidColorBrush(accent()); number.Foreground = tint;
        number.Text = data!.Tall ? $"Volume {e.N}" : part!.Extra ? "Special" : data.Parts.Count(p => !p.Extra) > 1 && part.N > 0 ? $"{part.Label}, episode {e.N}" : $"Episode {e.N}" + (e.Last ? ", the last one" : "");
        title.Text = veil ? "Not seen yet" : e.Title; Look.Show(title, veil || e.Title != number.Text);
        Look.Put(facts, string.Join("   ", new[] { e.Score > 0 ? $"{e.Score:0.0} of 10" : null, string.IsNullOrEmpty(e.When) ? null : e.Out ? e.When : "Out " + e.When, e.Mins > 0 ? $"{e.Mins:0} minutes" : null }.Where(s => s is not null)));
        Look.Put(text, veil ? "The picture and what happens are hidden until you have seen it." : string.IsNullOrEmpty(e.Text) ? (e.Out ? "Nobody has written about this one yet." : "") : e.Text);
        Look.Put(crew, string.Join(". ", new[] { e.By is null ? null : "Directed by " + e.By, e.Wrote is null ? null : "Written by " + e.Wrote, veil || e.Guests.Count == 0 ? null : "With " + string.Join(", ", e.Guests.Take(5).Select(g => string.IsNullOrEmpty(g.Sub) ? g.Title : $"{g.Title} as {g.Sub}")) }.Where(s => s is not null)));
        Buttons(e);
        big.Text = e.N.ToString();
        if (move) { Motion.Cascade(words.Children.Where(c => c.Visibility == Visibility.Visible), 0, 14, 35); }
        var url = veil ? null : e.Big ?? e.Still;
        if (url is null) { still.Source = null; return; }
        if (!Art.Here(url) && Art.Here(e.Still)) await Lay(e.Still, me);          // the small one is already here
        await Lay(url, me);
    }
    async Task Lay(string? url, int me)
    {
        if (await Art.File_(url, first: true) is not { } path || me != turn || asleep) return;
        still.Source = new BitmapImage { DecodePixelType = DecodePixelType.Logical, DecodePixelWidth = (int)Math.Clamp(frame.ActualWidth, 260, 720), UriSource = new Uri(path) }; Motion.FadeIn(still, 320); Motion.Settle(still, 1.05f);
    }
    void Buttons(Episode e)
    {
        acts.Children.Clear();
        if (data!.Tall) { if (e.Url is not null) acts.Children.Add(Look.Button("Open in Apple Books", "Act", () => Look.Browse(e.Url))); return; }
        if (e.At <= 0) return;
        if (!e.Out) return;
        if (Seen(e) && of() is { Unit: not null })
            acts.Children.Add(Look.Button(e.At == Done ? "I have not seen it" : "I am only up to here", "Act", () => Count(e.At == Done ? e.At - 1 : e.At)));
        else if (!Seen(e))
        {
            var b = Look.Button(e.At == Done + 1 ? "I watched it" : "I watched up to here", "Act", () => Count(e.At)); var c = accent();
            b.Background = new SolidColorBrush(c); b.Foreground = new SolidColorBrush(Color.FromArgb(255, 11, 11, 14)); b.Resources["ButtonBackgroundPointerOver"] = new SolidColorBrush(Color.FromArgb(225, c.R, c.G, c.B)); b.Resources["ButtonBackgroundPressed"] = new SolidColorBrush(Color.FromArgb(190, c.R, c.G, c.B)); b.Resources["ButtonForegroundPointerOver"] = b.Resources["ButtonForegroundPressed"] = b.Foreground;
            acts.Children.Add(b);
        }
    }
    void Count(int to) => act(new Ask { Op = "step", By = to - Done }, null);

    /// The title changed: ticks, buttons and the count are drawn again, and after "I watched it" the next episode comes up.
    int before = -1;
    public void Again()
    {
        if (data is null || part is null) return;
        var done = Done; var grew = before >= 0 && done > before; before = done;
        Pills(); Line();
        for (var i = 0; i < tiles.Count; i++) { var was = tiles[i].Mine; var is_ = Seen(part.Eps[i]); if (was != is_) { tiles[i].Own(is_); if (is_ && tiles[i].Holder is UIElement el) Look.Tick(el); } }
        if (mapped) Map();
        if (grew && now is { } e && e.At == done)
        {
            var next = data.Parts.Where(p => !p.Extra).SelectMany(p => p.Eps.Select(x => (p, x))).FirstOrDefault(x => x.x.At == done + 1 && x.x.Out);
            if (next.x is not null) { if (next.p != part) Season(next.p, next.x, true); else { Pick(next.x, true); if (hide) Season(part, next.x, false); else Along(next.x); } return; }
        }
        if (now is not null) Buttons(now);
    }
    void Along(Episode e) { var w = Tile.Broad("episode") + 16; run.ChangeView(Math.Max(0, part!.Eps.IndexOf(e) * w - 40), null, null, !Look.Motion); }

    // ---------------------------------------------------------------- the whole run at a glance
    // One hue from dark (low) to light (high), checked against this background; the number stands in every cell, so the colour never carries it alone.
    static readonly Color[] Steps = [Color.FromArgb(255, 58, 36, 14), Color.FromArgb(255, 92, 55, 16), Color.FromArgb(255, 134, 80, 20), Color.FromArgb(255, 181, 111, 31), Color.FromArgb(255, 226, 146, 54), Color.FromArgb(255, 255, 196, 112), Color.FromArgb(255, 255, 230, 184)];
    static readonly (double From, string Label)[] Marks = [(0, "under 6"), (6, "6"), (6.8, "6.8"), (7.4, "7.4"), (8, "8"), (8.6, "8.6"), (9.2, "9.2 and up")];
    static int Level(double score) { var i = 0; while (i + 1 < Marks.Length && score >= Marks[i + 1].From - 0.0001) i++; return i; }
    void Map()
    {
        map.Children.Clear(); map.RowDefinitions.Clear(); map.RowSpacing = 14; map.RowDefinitions.Add(new() { Height = GridLength.Auto }); map.RowDefinitions.Add(new() { Height = GridLength.Auto });
        var parts = data!.Parts.Where(p => !p.Extra && p.Eps.Any(e => e.Score > 0)).ToList(); var most = parts.Max(p => p.Eps.Count); const int gap = 3, side = 132;
        var wide = most > 30 ? 25 : most; var cell = Math.Clamp(Math.Floor((ActualWidth - 112 - side - 150) / wide) - gap, 42, 92); var high = cell > 60 ? 42 : 34; var body = new StackPanel { Spacing = gap };
        TextBlock Small(string s, double w) => new() { Text = s, FontSize = 12, Opacity = 0.66, Width = w, TextAlignment = TextAlignment.Center };
        var heads = new StackPanel { Orientation = Orientation.Horizontal, Spacing = gap, Margin = new(side, 0, 0, 2) }; for (var n = 1; n <= wide; n++) heads.Children.Add(Small(n.ToString(), cell)); body.Children.Add(heads);
        foreach (var p in parts)
            for (var at = 0; at < p.Eps.Count; at += wide)
            {
                var row = new StackPanel { Orientation = Orientation.Horizontal, Spacing = gap }; var rated = p.Eps.Where(e => e.Score > 0).ToList();
                row.Children.Add(new StackPanel { Width = side - gap, VerticalAlignment = VerticalAlignment.Center, Children = { new TextBlock { Text = at == 0 ? p.Label : "", FontSize = 13.5, FontWeight = FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis } } });
                foreach (var e in p.Eps.Skip(at).Take(wide))
                {
                    var l = Level(e.Score); var none = e.Score <= 0; var back = none ? Color.FromArgb(0x12, 255, 255, 255) : Steps[l]; var ink = new SolidColorBrush(l >= 3 && !none ? Color.FromArgb(255, 20, 14, 6) : Color.FromArgb(255, 255, 246, 232));
                    var b = new Button { Width = cell, Height = high, Padding = new(0), CornerRadius = new(4), BorderThickness = new(0), Background = new SolidColorBrush(back), Foreground = ink, Content = none ? "" : $"{e.Score:0.0}", FontSize = 13, FontWeight = FontWeights.SemiBold };
                    b.Resources["ButtonBackgroundPointerOver"] = b.Resources["ButtonBackgroundPressed"] = b.Background; b.Resources["ButtonForegroundPointerOver"] = b.Resources["ButtonForegroundPressed"] = ink;
                    if (Seen(e)) { b.BorderThickness = new(0, 0, 0, 3); b.BorderBrush = Look.Ink(255); b.Resources["ButtonBorderBrushPointerOver"] = b.Resources["ButtonBorderBrushPressed"] = b.BorderBrush; }
                    Called(b, $"{p.Label}, episode {e.N}{(Veil(e) ? "" : $": {e.Title}")}{(none ? ", not rated yet" : $". {e.Score:0.0} of 10")}{(Seen(e) ? ". Seen" : "")}");
                    b.PointerEntered += (_, _) => Motion.Spring(b, 1.12f); b.PointerExited += (_, _) => Motion.Spring(b, 1, 0.8f);
                    b.Click += (_, _) => { ((RadioButton)tools.Children[0]).IsChecked = true; Season(p, e, false); }; row.Children.Add(b);
                }
                if (rated.Count > 1 && at == 0) row.Children.Add(new TextBlock { Text = $"{rated.Average(e => e.Score):0.0} on average", FontSize = 13, Opacity = 0.7, VerticalAlignment = VerticalAlignment.Center, Margin = new(10, 0, 0, 0) });
                body.Children.Add(row);
            }
        var side_ = new ScrollViewer { Content = body, HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false, Padding = new(0, 4, 0, 14) }; map.Children.Add(side_);
        var key = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14 };
        for (var i = 0; i < Steps.Length; i++) key.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children = { new Border { Width = 16, Height = 16, CornerRadius = new(3), Background = new SolidColorBrush(Steps[i]) }, new TextBlock { Text = Marks[i].Label, FontSize = 12.5, Opacity = 0.75 } } });
        var best = parts.SelectMany(p => p.Eps.Select(e => (p, e))).MaxBy(x => x.e.Score);
        key.Children.Add(new TextBlock { FontSize = 13, Opacity = 0.85, Margin = new(12, 0, 0, 0), Text = $"Best: {best.p.Label}, episode {best.e.N}{(Veil(best.e) ? "" : $", {best.e.Title}")}. A white line under a number means you have seen it." });
        Grid.SetRow(key, 1); map.Children.Add(new ScrollViewer { Content = key, HorizontalScrollMode = ScrollMode.Enabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Hidden, VerticalScrollMode = ScrollMode.Disabled, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false }); Grid.SetRow((FrameworkElement)map.Children[1], 1);
        Motion.Cascade(body.Children, 0, 12, 40);
    }

    public void Sleep() { asleep = true; still.Source = null; strip.ItemsSource = null; map.Children.Clear(); }
    public void Wake() { if (!asleep) return; asleep = false; if (data is null) return; strip.ItemsSource = tiles; if (mapped) Map(); if (now is { } e) { var u = Veil(e) ? null : e.Big ?? e.Still; if (u is not null) _ = Lay(u, turn); } }
    public bool Empty => data is null;
}
