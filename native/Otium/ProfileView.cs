using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// You: what your own lists say about you, your goals, and the accounts behind it.
public sealed partial class ProfileView : UserControl, IScreen
{
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly StackPanel body = new() { Spacing = 44, Margin = new(56, 76, 56, 34) };
    readonly ItemsRepeater rows = new() { ItemTemplate = Look.RowT, VerticalCacheLength = 0.5, Layout = new Shelving() };
    readonly System.Collections.ObjectModel.ObservableCollection<Row> lines = []; Grid? halves;
    ProfileData? data; bool asleep; double wasAt;
    static readonly Color Warm = Color.FromArgb(255, 255, 180, 84);
    public Color Ground => Color.FromArgb(255, 14, 14, 18);
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public ProfileView()
    {
        var all = new StackPanel(); all.Children.Add(body); all.Children.Add(rows); all.Children.Add(new Border { Height = 40 });
        scroll.Content = all; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } };
        scroll.ViewChanged += (_, _) => Moved?.Invoke(); rows.ElementPrepared += Look.RowReady; SizeChanged += (_, _) => { if (halves is not null) Fold(halves); }; _ = Load();
    }
    static TextBlock T(string text, double size, double opacity = 1, bool bold = false) => new() { Text = text, FontSize = size, Opacity = opacity, FontWeight = bold ? Microsoft.UI.Text.FontWeights.SemiBold : Microsoft.UI.Text.FontWeights.Normal, TextWrapping = TextWrapping.Wrap };
    async Task Load()
    {
        var d = await Engine.Get("profile", Wire.Default.ProfileData);
        if (d is null || d.Error is not null) { body.Children.Clear(); body.Children.Add(T("Your profile could not be read. Close the app and open it again.", 16)); return; }
        data = d; foreach (var r in d.Rows) r.Ready(); Merge.Rows(lines, d.Rows);
        body.Children.Clear(); if (!asleep && rows.ItemsSource is null) rows.ItemsSource = lines;

        var name = d.Name == "" ? "You" : d.Name;
        var head = new Grid { ColumnSpacing = 26 }; head.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); head.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); head.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        head.Children.Add(new Border { Width = 104, Height = 104, CornerRadius = new(52), Background = new SolidColorBrush(Warm), Child = new TextBlock { Text = name[..1].ToUpper(), FontFamily = Look.Poster, FontSize = 62, Foreground = new SolidColorBrush(Ground), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 0, 0, 6) } });
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center }; words.Children.Add(new TextBlock { Text = name, FontFamily = Look.Poster, FontSize = 64, LineHeight = 62, LineStackingStrategy = LineStackingStrategy.BlockLineHeight }); if (d.Line != "") words.Children.Add(T(d.Line, 15.5, 0.8)); Grid.SetColumn(words, 1); head.Children.Add(words);
        var doors = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, VerticalAlignment = VerticalAlignment.Center }; doors.Children.Add(Look.Button("Accounts and settings", "Act", MainWindow.Now.Accounts)); Grid.SetColumn(doors, 2); head.Children.Add(doors);
        body.Children.Add(head);

        if (d.Stats.Count > 0)
        {
            var line = new VariableSizedWrapGrid { Orientation = Orientation.Horizontal, ItemWidth = 190, ItemHeight = 84 };
            foreach (var s in d.Stats) { var p = new StackPanel(); var n = new TextBlock { Text = s.N.ToString("N0"), FontFamily = Look.Poster, FontSize = 46, LineHeight = 46, LineStackingStrategy = LineStackingStrategy.BlockLineHeight }; Motion.Count(n, s.N); p.Children.Add(n); p.Children.Add(T(s.Label, 13.5, 0.7)); line.Children.Add(p); }
            body.Children.Add(line);
        }
        halves = new Grid { ColumnSpacing = 72, RowSpacing = 40 }; halves.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); halves.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); halves.RowDefinitions.Add(new() { Height = GridLength.Auto }); halves.RowDefinitions.Add(new() { Height = GridLength.Auto });
        var at = 0; void Half(UIElement e) { Grid.SetColumn((FrameworkElement)e, at % 2); Grid.SetRow((FrameworkElement)e, at / 2); halves.Children.Add(e); at++; }
        if (d.Genres.Count > 0) Half(Genres(d)); if (d.Rated > 0) Half(Ratings(d)); Half(Goals(d)); if (d.Courses.Count > 0) Half(Courses(d));
        body.Children.Add(halves);
        Fold(halves);

        var acc = new StackPanel { Spacing = 14 }; acc.Children.Add(new TextBlock { Text = "Where this comes from", Style = Look.Of("Head") });
        var chips = new VariableSizedWrapGrid { Orientation = Orientation.Horizontal, ItemWidth = 250, ItemHeight = 54 };
        foreach (var a in d.Accounts) { var p = new StackPanel(); p.Children.Add(T(a.Name, 15, 1, true)); p.Children.Add(T(a.State == "bad" ? "Needs attention" : a.Line.Split(',')[0], 13, 0.7)); chips.Children.Add(p); }
        acc.Children.Add(d.Accounts.Count > 0 ? chips : T("No accounts yet. Connect one and your lists appear here by themselves.", 14.5, 0.8));
        body.Children.Add(acc);
    }
    void Fold(Grid g) { var narrow = ActualWidth is > 0 and < 940; for (var i = 0; i < g.Children.Count; i++) { var e = (FrameworkElement)g.Children[i]; while (g.RowDefinitions.Count < 4) g.RowDefinitions.Add(new() { Height = GridLength.Auto }); Grid.SetColumn(e, narrow ? 0 : i % 2); Grid.SetRow(e, narrow ? i : i / 2); Grid.SetColumnSpan(e, narrow ? 2 : 1); } }

    static StackPanel Part(string head, string? sub) { var p = new StackPanel { Spacing = 9 }; p.Children.Add(new TextBlock { Text = head, Style = Look.Of("Head") }); if (sub is not null) p.Children.Add(new TextBlock { Text = sub, Style = Look.Of("Soft"), Margin = new(0, -6, 0, 6) }); return p; }
    static Grid Bar(string label, double share, string value)
    {
        var g = new Grid { ColumnSpacing = 14, Height = 24 }; g.ColumnDefinitions.Add(new() { Width = new(112) }); g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); g.ColumnDefinitions.Add(new() { Width = new(92) });
        g.Children.Add(new TextBlock { Text = label, FontSize = 14, VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis });
        var track = new Grid { Height = 8, CornerRadius = new(4), Background = new SolidColorBrush(Color.FromArgb(0x1A, 255, 255, 255)) }; track.ColumnDefinitions.Add(new() { Width = new(Math.Max(0.001, share), GridUnitType.Star) }); track.ColumnDefinitions.Add(new() { Width = new(Math.Max(0, 1 - share), GridUnitType.Star) });
        var fill = new Border { CornerRadius = new(4), Background = new SolidColorBrush(Warm) }; if (share > 0) Motion.Grow(fill, false, 120); track.Children.Add(fill); Grid.SetColumn(track, 1); g.Children.Add(track);
        var v = new TextBlock { Text = value, FontSize = 13, Opacity = 0.75, VerticalAlignment = VerticalAlignment.Center, TextAlignment = TextAlignment.Right }; Grid.SetColumn(v, 2); g.Children.Add(v); return g;
    }
    static UIElement Genres(ProfileData d)
    {
        var p = Part("What you watch most", "Films, series and anime you finished, and your average rating");
        foreach (var g in d.Genres) p.Children.Add(Bar(g.Label, g.Share, g.Hint == "" ? $"{g.N:N0}" : $"{g.N:N0}   {g.Hint}"));
        return p;
    }
    static UIElement Ratings(ProfileData d)
    {
        var p = Part("How you rate", $"{d.Rated:N0} ratings, {d.Average:0.0} on average"); double top = Math.Max(1, d.Hist.Max());
        var g = new Grid { ColumnSpacing = 6, Height = 232 }; g.RowDefinitions.Add(new() { Height = new(1, GridUnitType.Star) }); g.RowDefinitions.Add(new() { Height = new(26) });
        for (var i = 0; i < d.Hist.Count; i++)
        {
            g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) });
            var col = new StackPanel { VerticalAlignment = VerticalAlignment.Bottom, Spacing = 5 };
            if (d.Hist[i] > 0) col.Children.Add(new TextBlock { Text = d.Hist[i].ToString("N0"), FontSize = 12.5, Opacity = 0.75, HorizontalAlignment = HorizontalAlignment.Center });
            var bar = new Border { Height = d.Hist[i] == 0 ? 2 : 4 + 172 * d.Hist[i] / top, CornerRadius = new(4), Background = new SolidColorBrush(d.Hist[i] == 0 ? Color.FromArgb(0x1A, 255, 255, 255) : Warm) }; if (d.Hist[i] > 0) Motion.Grow(bar, true, 120 + i * 45); col.Children.Add(bar); Grid.SetColumn(col, i); g.Children.Add(col);
            var n = new TextBlock { Text = (i + 1).ToString(), FontSize = 13, Opacity = 0.75, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Bottom }; Grid.SetColumn(n, i); Grid.SetRow(n, 1); g.Children.Add(n);
        }
        p.Children.Add(g); return p;
    }
    UIElement Goals(ProfileData d)
    {
        var p = Part($"This year", $"Finished in {d.Year}, and the goal you set");
        foreach (var g in d.Goals)
        {
            var line = new Grid { ColumnSpacing = 14 }; line.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); line.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
            line.Children.Add(Bar(g.Label, g.N > 0 ? Math.Min(1, g.Done / g.N) : 0, g.N > 0 ? $"{g.Done} of {g.N:N0}" : $"{g.Done}"));
            var box = new TextBox { PlaceholderText = "Your goal", Text = g.N > 0 ? g.N.ToString("0") : "", Width = 130, InputScope = new() { Names = { new Microsoft.UI.Xaml.Input.InputScopeName(Microsoft.UI.Xaml.Input.InputScopeNameValue.Number) } } };
            var fly = new Flyout(); var save = Look.Button("Save", "Small", async () => { fly.Hide(); int.TryParse(box.Text, out var n); await Engine.Post("me", new Ask { Op = "goal", Kind = g.Kind, N = n }); await Load(); });
            fly.Content = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { box, save } };
            var set = new Button { Content = g.N > 0 ? "Change" : "Set a goal", Style = Look.Of("Link"), Flyout = fly }; Grid.SetColumn(set, 1); line.Children.Add(set); p.Children.Add(line);
        }
        return p;
    }
    static UIElement Courses(ProfileData d)
    {
        var p = Part("Languages", $"{d.Xp:N0} XP on Duolingo"); var top = d.Courses.Max(c => c.N);
        foreach (var c in d.Courses) p.Children.Add(Bar(c.Label, c.N / Math.Max(1, top), $"{c.N:N0}")); return p;
    }
    public Task Fresh() => Load();
    public void Land() { }
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; rows.ItemsSource = null; }
    public void Wake() { if (!asleep) return; asleep = false; rows.ItemsSource = lines; UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); }
}
