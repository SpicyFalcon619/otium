using System.Globalization;
using Microsoft.UI.Text;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.Foundation;

namespace Otium;

/// Your part of a game you have on Steam: how many achievements, how long you played, what the game itself counted, and every achievement with the day you got it or how close you are.
public sealed partial class FeatsView : UserControl
{
    const int Step = 60;
    readonly StackPanel all = new() { Margin = new(56, 8, 56, 34) }, tabs = new() { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new(0, 24, 0, 0) }, sum = new() { VerticalAlignment = VerticalAlignment.Center }, counts = new();
    readonly TextBlock head = new() { Style = Look.Of("Head"), VerticalAlignment = VerticalAlignment.Center }, unit = new() { FontSize = 15, Opacity = 0.75 }, of = new() { FontSize = 22, FontWeight = FontWeights.SemiBold }, says = new() { Style = Look.Of("Soft"), Margin = new(0, 10, 0, 0) }, under = new() { Style = Look.Of("Soft"), Margin = new(0, 14, 0, 0) };
    readonly TextBlock big = Look.Caps("", 92);
    readonly Gauge bar = new() { Margin = new(0, 12, 0, 0) };
    readonly Grid band = new() { ColumnSpacing = 64, RowSpacing = 24, Margin = new(0, 12, 0, 0) };
    readonly Even facts = new() { Least = 150, Gap = 24, Full = true, VerticalAlignment = VerticalAlignment.Center }, cards = new() { Least = 330, Gap = 12, Margin = new(0, 18, 0, 0) };
    readonly StackPanel more = new() { Orientation = Orientation.Horizontal, Margin = new(0, 14, 0, 0) };
    FeatsData? data; string? id; string drawn = ""; bool asleep, left, wide = true, whole, busy; int shown; long asked;
    int Few { get { var w = (XamlRoot?.Size.Width ?? 1400) - 112; var n = Math.Max(1, (int)((w + cards.Gap) / (cards.Least + cards.Gap))); return n == 1 ? 4 : n * 2; } }          // two full lines
    /// The list is on the page, so the shop's row with a few of the same is not needed.
    public bool Has => data is { Feats.Count: > 0 };
    public event Action? Came;

    public FeatsView()
    {
        Visibility = Visibility.Collapsed;
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { of, unit } }; sum.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 16, Children = { big, words } }); sum.Children.Add(bar); sum.Children.Add(says);
        band.ColumnDefinitions.Add(new()); band.ColumnDefinitions.Add(new()); band.RowDefinitions.Add(new() { Height = GridLength.Auto }); band.RowDefinitions.Add(new() { Height = GridLength.Auto }); band.Children.Add(sum); band.Children.Add(facts);
        foreach (var x in new UIElement[] { head, band, counts, tabs, cards, more, under }) all.Children.Add(x); Content = all;
        SizeChanged += (_, e) => { if (wide != (wide = e.NewSize.Width >= 900)) Sides(); };
        Loaded += (_, _) => { MainWindow.Now.Activated -= Back; MainWindow.Now.Activated += Back; }; Unloaded += (_, _) => MainWindow.Now.Activated -= Back;
    }
    /// You may just have played it.
    void Back(object _, WindowActivatedEventArgs e) { if (e.WindowActivationState != WindowActivationState.Deactivated) _ = Fresh(); }

    public async Task Load(string id)
    {
        this.id = id; if (await Ask(true) is { Total: > 0, Unsure: false } here) Fill(here);           // what this PC knows stands at once
        await Fresh(true);
    }
    public async Task Fresh(bool now = false)
    {
        if (id is null || asleep || busy || !now && Environment.TickCount64 - asked < 120_000) return;
        busy = true; asked = Environment.TickCount64; var d = await Ask(false); busy = false; if (d is not null) Fill(d);
    }
    async Task<FeatsData?> Ask(bool quick) => await Engine.Get($"feats?id={Uri.EscapeDataString(id!)}{(quick ? "&quick=1" : "")}", Wire.Default.FeatsData) is { Error: null, None: false } d ? d : null;

    void Fill(FeatsData d)
    {
        var first = data is null; var mark = System.Text.Json.JsonSerializer.Serialize(d, Wire.Default.FeatsData); if (mark == drawn) return; drawn = mark; data = d;
        if (first) { left = d.Done == 0; shown = Few; } else if (d.Done == 0) left = true; else if (d.Done >= d.Total) left = false;
        if (asleep) return;
        Draw(); if (first) { Look.Show(this, true); Motion.Enter(this, 0, 26); }
        Came?.Invoke();
    }
    static string N(int n) => n.ToString("N0", CultureInfo.InvariantCulture);
    void Draw()
    {
        if (data is not { } d) return;
        head.Text = d.Done > 0 || d.Facts.Count > 0 ? "Your progress" : "Achievements";
        Look.Show(sum, d.Total > 0); Look.Show(bar, !d.Unsure); big.Text = N(d.Unsure ? d.Total : d.Done); of.Text = d.Unsure ? "" : $"of {N(d.Total)}"; Look.Show(of, !d.Unsure); unit.Text = d.Total == 1 ? "achievement" : "achievements"; if (d.Total > 0) bar.To((double)d.Done / d.Total);
        var usual = d.Average > 0 ? $"Players have {N(d.Average)} on average." : ""; Look.Put(says, d.Unsure ? usual : d.Done >= d.Total ? "You have them all. " + usual : d.Done == 0 ? "None unlocked yet. " + usual : usual);
        facts.Children.Clear(); foreach (var f in d.Facts) facts.Children.Add(new StackPanel { Children = { new TextBlock { Text = f.Value, FontFamily = Look.Poster, FontSize = 34, LineHeight = 38, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap }, new TextBlock { Text = f.Label, Style = Look.Of("Soft") } } });
        Look.Show(facts, d.Facts.Count > 0); Sides(); Counts(); Tabs(); Cards();
    }
    void Sides()
    {
        var two = wide && sum.Visibility == Visibility.Visible && facts.Visibility == Visibility.Visible; Grid.SetColumn(facts, two ? 1 : 0); Grid.SetRow(facts, two || sum.Visibility == Visibility.Collapsed ? 0 : 1);
        band.ColumnDefinitions[0].Width = new(1, GridUnitType.Star); band.ColumnDefinitions[1].Width = two ? new(1.35, GridUnitType.Star) : new(0); band.ColumnSpacing = two ? 64 : 0; band.RowSpacing = two || sum.Visibility == Visibility.Collapsed || facts.Visibility == Visibility.Collapsed ? 0 : 24; sum.MaxWidth = two ? double.PositiveInfinity : 560; sum.HorizontalAlignment = HorizontalAlignment.Stretch;
    }

    /// What the game counted itself: kills, wins, rounds. A few, and the rest when you want them.
    void Counts()
    {
        counts.Children.Clear(); Look.Show(counts, data!.Stats.Count > 0); if (data.Stats.Count == 0) return; const int some = 8;
        var list = new Even { Least = 300, Gap = 0, Side = 40, Margin = new(0, 22, 0, 0) };
        foreach (var s in data.Stats.Take(whole || data.Stats.Count <= some + 2 ? int.MaxValue : some))
        {
            var g = new Grid { ColumnSpacing = 14, Height = 38, BorderBrush = Look.Ink(0x1F), BorderThickness = new(0, 0, 0, 1) }; g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); g.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
            var l = new TextBlock { Text = s.Label, FontSize = 14, Opacity = 0.75, TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center }; var v = new TextBlock { Text = s.Value, FontSize = 14.5, FontWeight = FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center }; Grid.SetColumn(v, 1); g.Children.Add(l); g.Children.Add(v); list.Children.Add(g);
        }
        counts.Children.Add(list);
        if (!whole && data.Stats.Count > some + 2) { var b = Look.Button($"Show all {data.Stats.Count} numbers", "Small", () => Look.Grow(this, () => { whole = true; Counts(); })); b.HorizontalAlignment = HorizontalAlignment.Left; b.Margin = new(0, 14, 0, 0); counts.Children.Add(b); }
    }
    void Tabs()
    {
        var d = data!; tabs.Children.Clear(); Look.Show(tabs, false); var toGet = d.Total - d.Done; if (d.Done == 0 || toGet <= 0 || d.Feats.All(f => f.Done)) { if (d.Feats.Count > 0 && d.Feats.All(f => f.Done)) left = false; return; }
        Look.Show(tabs, true); foreach (var (text, on) in new[] { ($"Unlocked, {N(d.Done)}", false), ($"Still to get, {N(toGet)}", true) })
        {
            var b = new RadioButton { Content = text, Style = Look.Of("Pill"), GroupName = "feats" + GetHashCode(), IsChecked = on == left };
            b.Checked += (_, _) => { if (left == on) return; left = on; shown = Few; Look.Grow(this, () => Cards()); Motion.Enter(cards, on ? 40 : -40, 0, 0, 380); }; tabs.Children.Add(b);
        }
    }
    void Cards()
    {
        cards.Children.Clear(); more.Children.Clear(); if (asleep || data is not { } d) return;
        var list = d.Feats.Where(f => f.Done != left).ToList(); foreach (var f in list.Take(shown)) cards.Children.Add(Card(f)); Look.Show(cards, list.Count > 0);
        void Next()
        {
            more.Children.Clear(); Look.Show(more, list.Count > shown); if (list.Count <= shown) return; var n = Math.Min(Step, list.Count - shown);
            more.Children.Add(Look.Button(shown + n >= list.Count ? $"Show all {N(list.Count)}" : $"Show {n} more", "Small", () => Look.Grow(this, () => { var add = list.Skip(shown).Take(n).Select(Card).ToList(); shown += n; foreach (var c in add) cards.Children.Add(c); Motion.Cascade(add.Take(18), 0, 14, 20); Next(); (more.Children.FirstOrDefault() as Control)?.Focus(FocusState.Programmatic); })));
        }
        Next(); Look.Put(under, string.Join(" ", new[] { left && d.Hidden > 0 ? $"{(list.Count > 0 ? $"{N(d.Hidden)} more" : N(d.Hidden))} {(d.Hidden == 1 ? "is" : "are")} hidden. Steam tells what {(d.Hidden == 1 ? "it is" : "they are")} once you have {(d.Hidden == 1 ? "it" : "them")}." : null, d.Note }.Where(s => !string.IsNullOrEmpty(s))));
    }
    static Grid Card(Feat f)
    {
        var g = new Grid { ColumnSpacing = 14, Padding = new(12), CornerRadius = new(12), Background = Look.Ink(0x12), MinHeight = 88 }; g.ColumnDefinitions.Add(new() { Width = new(64) }); g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) });
        var icon = new Image { Width = 64, Height = 64, Stretch = Stretch.UniformToFill, Opacity = f.Done ? 1 : 0.8 }; g.Children.Add(new Border { Width = 64, Height = 64, CornerRadius = new(8), Background = Look.Ink(0x14), VerticalAlignment = VerticalAlignment.Top, Child = icon });
        var name = new TextBlock { Text = f.Title, FontSize = 14.5, FontWeight = FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis }; var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { name } }; Grid.SetColumn(words, 1); g.Children.Add(words);
        if (f.Text != "") words.Children.Add(new TextBlock { Text = f.Text, FontSize = 13, LineHeight = 18, Opacity = 0.78, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new(0, 1, 0, 0) });
        if (f.Steps != "") { var bar = new Gauge { Margin = new(0, 8, 0, 2) }; bar.To(f.Part); words.Children.Add(bar); }
        var few = f.Share is > 0 and < 5; var share = f.Share <= 0 ? null : $"{f.Share.ToString("0.#", CultureInfo.InvariantCulture)}% of players"; var line = string.Join(", ", new[] { f.Steps != "" ? f.Steps : f.When != "" ? f.When : null, share is not null && few && f.Done ? $"rare, {share}" : share }.Where(s => s is not null)); if (line.Length > 0) line = char.ToUpperInvariant(line[0]) + line[1..];
        var foot = new TextBlock { Text = line, FontSize = 12.5, Margin = new(0, 4, 0, 0), TextWrapping = TextWrapping.Wrap, Opacity = few && f.Done ? 1 : 0.7 }; if (few && f.Done) foot.Foreground = new SolidColorBrush(Prefs.On(Prefs.Accent, 4.6)); if (foot.Text != "") words.Children.Add(foot);
        ToolTipService.SetToolTip(g, f.Text == "" ? f.Title : $"{f.Title}\n{f.Text}"); _ = Lay(icon, f.Icon); return g;
    }
    static async Task Lay(Image to, string? url) { if (await Art.Load(url, 64, null, 64) is not { } pic) return; to.Source = pic; Motion.FadeIn((UIElement)to.Parent, 240); }

    public void Sleep() { asleep = true; cards.Children.Clear(); more.Children.Clear(); }
    public void Wake() { if (!asleep) return; asleep = false; if (data is not null) Draw(); _ = Fresh(); }
}

/// Columns of the same width, as many as there is room for, or with Full no more than there are things. Everything in a line is as tall as the tallest in it.
public sealed partial class Even : Panel
{
    public bool Full { get; set; } public double Least { get; set; } = 200; public double Gap { get; set; } = 12; public double Side { get => side ?? Gap; set => side = value; }
    double? side; readonly List<double> lines = [];
    (int Many, double Wide) Cut(double w) { var n = Math.Max(1, (int)((w + Side) / (Least + Side))); if (Full) n = Math.Min(n, Math.Max(1, Children.Count)); return (n, Math.Max(0, (w - (n - 1) * Side) / n)); }
    protected override Size MeasureOverride(Size room)
    {
        var w = double.IsInfinity(room.Width) ? Least : room.Width; var (n, wide) = Cut(w); lines.Clear();
        for (var i = 0; i < Children.Count; i++) { Children[i].Measure(new(wide, double.PositiveInfinity)); if (i % n == 0) lines.Add(0); lines[^1] = Math.Max(lines[^1], Children[i].DesiredSize.Height); }
        return new(w, lines.Sum() + Math.Max(0, lines.Count - 1) * Gap);
    }
    protected override Size ArrangeOverride(Size size)
    {
        var (n, wide) = Cut(size.Width); double y = 0; for (var i = 0; i < Children.Count; i++) { if (i > 0 && i % n == 0) y += lines[i / n - 1] + Gap; if (i / n < lines.Count) Children[i].Arrange(new(i % n * (wide + Side), y, wide, lines[i / n])); }
        return size;
    }
}
