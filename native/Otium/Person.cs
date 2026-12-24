using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.UI;

namespace Otium;

/// Your picture in a circle. Without one: your initial on the accent colour.
public sealed partial class Face : UserControl
{
    readonly Microsoft.UI.Xaml.Shapes.Ellipse round = new(); readonly TextBlock letter; readonly FontIcon nobody; readonly double size; string shown = "";
    public Face(double size)
    {
        this.size = size; Width = Height = size; IsTabStop = false; var ink = new SolidColorBrush(Prefs.Dark);
        letter = Look.Caps("", Math.Round(size * 0.62)); letter.Foreground = ink; letter.HorizontalAlignment = HorizontalAlignment.Center; letter.IsTextScaleFactorEnabled = false;
        nobody = new() { Glyph = "\uE77B", FontSize = size * 0.44, Foreground = ink };
        Content = new Grid { Children = { new Microsoft.UI.Xaml.Shapes.Ellipse { Style = Look.Of("LampFill") }, letter, nobody, round } };        // real circles: a box with round corners shows its corners at this size
        Show();
    }
    /// As it is known now. The same picture is not read twice.
    public void Show()
    {
        if (MainWindow.Now is null) return;               // the bar makes one before there is a window
        var s = MainWindow.Now.State; letter.Text = s.Name == "" ? "" : s.Name[..1].ToUpper(); Look.Show(nobody, s.Name == ""); if (shown == s.Pic) return; shown = s.Pic;
        round.Fill = Prefs.Own(s.Pic) is { } file ? new ImageBrush { Stretch = Stretch.UniformToFill, ImageSource = Art.Fill(file, size, size) } : null;
    }
}

/// The top of your profile: the banner, your picture, your name and your line. Settings shows the same thing as a card, so what you change there is what you get.
public sealed partial class ProfileHead : UserControl
{
    readonly bool card; readonly Grid root = new(), words = new() { ColumnSpacing = 26, VerticalAlignment = VerticalAlignment.Bottom };
    readonly Image back = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly GradientStop top = new() { Offset = 0 }, under = new() { Offset = 0.2 }, middle = new() { Offset = 0.45 }, low = new() { Offset = 0.45 }, end = new() { Offset = 1 }; readonly Face face;
    readonly TextBlock name, bio = new() { FontSize = 16, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis }, line = new() { FontSize = 14, Opacity = 0.74, TextWrapping = TextWrapping.Wrap };
    readonly Border veil = new(), shade;
    /// In the light theme like every big picture: a little to the right, its colours whole, melting into the page on every side.
    void Beside()
    {
        if (!wide) { back.Margin = new(0); veil.Background = shade.Background = null; if (card) root.Background = Look.Ink(0x12); return; }
        back.Margin = new(card ? 100 : 200, 0, 0, 0); veil.Margin = shade.Margin = new(-1); if (card) root.Background = new SolidColorBrush(Ground);
        veil.Background = Prefs.Melt(Ground, false, (0.16, 0.66, 1, 0)); shade.Background = card ? Prefs.Melt(Ground, true, (0.6, 1, 0, 0.9)) : Prefs.Melt(Ground, true, (0, 0.42, 0.95, 0), (0.46, 0.96, 0, 1));
    }
    string drawn = "-"; int turn; bool wide;
    public Color Ground { get; private set; } = Prefs.Room;
    public bool Wide => wide;
    public event Action? Painted;
    public StackPanel Doors { get; } = new() { Orientation = Orientation.Horizontal, Spacing = 10, VerticalAlignment = VerticalAlignment.Bottom, Margin = new(0, 0, 0, 6) };

    public ProfileHead(bool card)
    {
        this.card = card; face = new(card ? 84 : 124);
        name = new() { FontFamily = Look.Poster, FontSize = card ? 44 : 64, LineHeight = card ? 44 : 62, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextTrimming = TextTrimming.CharacterEllipsis, MaxLines = 1 };
        foreach (var w in new[] { GridLength.Auto, new(1, GridUnitType.Star), GridLength.Auto }) words.ColumnDefinitions.Add(new() { Width = w });
        var text = new StackPanel { VerticalAlignment = VerticalAlignment.Bottom, Children = { name, bio, line } }; Grid.SetColumn(text, 1); Grid.SetColumn(Doors, 2); words.Children.Add(face); words.Children.Add(text); words.Children.Add(Doors);
        words.Margin = card ? new(24, 24, 24, 22) : new(56, 84, 56, 0); if (card) { root.CornerRadius = new(16); root.Height = 236; root.Background = Look.Ink(0x12); }
        root.Children.Add(back); root.Children.Add(veil); root.Children.Add(shade = new Border { Background = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(0, 1), GradientStops = { top, under, middle, low, end } } }); root.Children.Add(words); Content = root;
        SizeChanged += (_, e) => { root.Clip = card ? null : new RectangleGeometry { Rect = new(0, 0, e.NewSize.Width, e.NewSize.Height) }; };
    }
    public async Task Show(ProfileData d)
    {
        name.Text = d.Name == "" ? "You" : d.Name; Look.Put(bio, d.Bio); Look.Put(line, card ? "" : d.Line); face.Show();
        var want = d.Banner == "auto" ? d.Art : d.Banner; if (want == drawn) return; drawn = want; var me = ++turn;
        var path = Prefs.Own(d.Banner) ?? (d.Banner == "auto" ? await Art.File_(d.Art, first: true) : null); if (me != turn) return;
        wide = path is not null; if (!card) root.Height = wide ? 380 : double.NaN; words.Margin = card ? new(24, 24, 24, 22) : wide ? new(56, 84, 56, 26) : new(56, 84, 56, 0);
        var tint = path is null || Prefs.Plain ? (Color?)null : await Art.Tint(path); if (me != turn) return;
        Ground = tint is { } c ? Prefs.Ground(c) : wide && !Prefs.Light ? Prefs.Dark : Prefs.Room;
        Color A(byte a) => wide ? Color.FromArgb(a, Ground.R, Ground.G, Ground.B) : Color.FromArgb(0, 0, 0, 0);
        if (Prefs.Light) Beside();
        else (top.Color, under.Color, middle.Color, low.Color, end.Color) = (A(card ? (byte)0x50 : (byte)0xC8), A(0x48), A(0x40), A(0x40), A(card ? (byte)0xF0 : (byte)255));       // the bar stands on the top of it
        back.Source = path is null ? null : Art.Fill(path, card ? 860 : Math.Clamp(ActualWidth, 640, 1600), card ? 236 : 380);
        if (path is not null) Motion.FadeIn(back, 420); Painted?.Invoke();
    }
    /// Out of sight the banner is let go; the next Show brings it back.
    public void Sleep() { turn++; drawn = "-"; back.Source = null; }
}
