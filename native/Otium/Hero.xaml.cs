using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Animation;
using Microsoft.UI.Xaml.Media.Imaging;
using Microsoft.UI.Xaml.Shapes;
using Windows.UI;

namespace Otium;

/// The big picture at the top of a section and of a title. It is part of the page, so it scrolls away with it.
public sealed partial class Hero : UserControl
{
    bool backIsA, asleep; int turn; string? shownBack, shownLogo;
    Tile? shown;
    public Color Ground { get; private set; } = Color.FromArgb(255, 11, 11, 14);
    public Color Accent { get; private set; } = Color.FromArgb(255, 205, 205, 214);
    public event Action? Painted;
    public UIElementCollection Buttons => Bar.Children;
    public Button? Lead;                                // the button that takes the colour of the picture

    public Hero()
    {
        InitializeComponent();
        SizeChanged += (_, e) => { Room(); Root.Clip = new RectangleGeometry { Rect = new(0, 0, e.NewSize.Width, e.NewSize.Height) }; };
    }
    public bool Page;                                   // the page of one title: its cover always stands beside the words
    public UIElement Art_ => CoverBox;
    public void Follow(ScrollViewer scroll) => Motion.Follow(scroll, Pics, Front);
    public void Start(ImageSource? cover) { if (!Page || cover is null) return; CoverArt.Source = cover; Look.Show(Sleeve, ActualWidth is 0 or > 900); Room(); UpdateLayout(); }
    public bool Land(string shape) => Motion.Give("cover", shape is "wide" or "thumb" ? Stage : Sleeve.Visibility == Visibility.Visible ? CoverBox : null);
    /// Big numbers under the name: what others gave it.
    public void Scores(List<Choice> all)
    {
        Numbers.Children.Clear(); Look.Show(Numbers, all.Count > 0);
        foreach (var s in all.Take(4))
        {
            var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 9 };
            p.Children.Add(new TextBlock { Text = s.Value, FontFamily = Look.Poster, FontSize = 36, LineHeight = 36, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, VerticalAlignment = VerticalAlignment.Center });
            p.Children.Add(new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { new TextBlock { Text = s.Label, FontSize = 13, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }, new TextBlock { Text = s.Text, FontSize = 12, Opacity = 0.7 } } }); Numbers.Children.Add(p);
        }
    }

    /// Music: the record in its sleeve. It comes out and turns while you listen.
    public void Record(Color label)
    {
        if (Disc.Children.Count > 0) return;
        Ellipse Ring(double size, byte v) => new() { Width = size, Height = size, Stroke = new SolidColorBrush(Color.FromArgb(v, 255, 255, 255)), StrokeThickness = 1, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        Disc.Width = Disc.Height = 306; Disc.Margin = new(0, 0, 12, 0); Disc.Children.Add(new Ellipse { Fill = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(1, 1), GradientStops = { new() { Offset = 0, Color = Color.FromArgb(255, 44, 44, 50) }, new() { Offset = 0.32, Color = Color.FromArgb(255, 14, 14, 17) }, new() { Offset = 0.5, Color = Color.FromArgb(255, 58, 58, 66) }, new() { Offset = 0.68, Color = Color.FromArgb(255, 14, 14, 17) }, new() { Offset = 1, Color = Color.FromArgb(255, 40, 40, 46) } } } });
        for (var r = 280; r > 120; r -= 22) Disc.Children.Add(Ring(r, 0x14));
        Disc.Children.Add(new Ellipse { Width = 104, Height = 104, Fill = new SolidColorBrush(label), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }); Disc.Children.Add(new Ellipse { Width = 12, Height = 12, Fill = new SolidColorBrush(Ground), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center });
        Disc.Children.Add(new Ellipse { Width = 7, Height = 7, Fill = new SolidColorBrush(Color.FromArgb(255, 14, 14, 17)), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 74, 0, 0) });
        Sleeve.Margin = new(0, 0, 130, 18);
    }
    bool spinning;
    public void Play(bool on) { if (Disc.Children.Count == 0 || on == spinning) return; spinning = on; Look.Show(Disc, true); Disc.UpdateLayout(); Motion.Slide(Disc, on ? 128 : 0); Motion.Spin(Disc, on); }
    void Room()                                         // a small window gives the words all the room
    {
        Look.Show(Strip, ActualWidth > 1240);
        if (Page) Look.Show(Sleeve, CoverArt.Source is not null && ActualWidth is 0 or > 900);
        if (!Page) Sleeve.Margin = new(0, 0, 12, 92);       // above the small pictures
        var alone = ActualWidth <= 1240 && Sleeve.Visibility == Visibility.Collapsed;
        ArtSide.Width = alone ? new(0) : new(Sleeve.Visibility == Visibility.Visible && ActualWidth <= 1240 ? 0.6 : 1, GridUnitType.Star);
    }
    public void Fit(double pageHeight) => Root.Height = Math.Clamp(pageHeight * 0.7, 420, 820);

    public void Thumbs(List<Tile>? tiles) { foreach (var t in tiles ?? []) t.Shape = "thumb"; Strip.ItemsSource = tiles; }
    void OnThumb(ItemsRepeater s, ItemsRepeaterElementPreparedEventArgs e) => Look.Ready(s, e);
    void OnThumbGone(ItemsRepeater s, ItemsRepeaterElementClearingEventArgs e) => Look.Gone(s, e);

    public async Task Show(Tile t, bool calm = false)
    {
        var same = calm && shown is not null && t.Back == shownBack && t.Logo == shownLogo;
        shown = t;
        Look.Put(Eyebrow, t.Eyebrow); Heading.Text = t.Title; Heading.FontSize = Heading.LineHeight = t.Title.Length > 34 ? 50 : 66;
        Look.Put(Meta, t.Meta); Look.Put(Why, t.Why); Look.Put(Blurb, t.Blurb);
        if (same) return;
        var me = ++turn; shownBack = t.Back; shownLogo = t.Logo;
        Heading.Visibility = Visibility.Visible; Mark.Visibility = Visibility.Collapsed; Mark.Source = null;
        if (Look.Motion && !calm) { Motion.Cascade(Words.Children.Where(c => c.Visibility == Visibility.Visible), 0, 20, 55); Motion.Enter(Bar, 0, 16, 260); }
        _ = Logo(t, me);
        var big = Art.File_(t.Back, first: true);
        if (!big.IsCompleted)                           // the big picture is still on its way: lay down the colours of the small one, never leave the last title's
        {
            if (!Art.Here(t.Poster ?? t.Wide)) { Fade(backIsA ? BackA : BackB, 0); if (!Page) Cover(null); }
            var soon = await Art.File_(t.Poster ?? t.Wide, first: true);
            if (me != turn || asleep) return;
            if (!big.IsCompleted && soon is not null) { var first = await Art.Tint(soon); if (me != turn || asleep) return; Paint(first); Cover(Page ? soon : null); Lay(soon, true); }
        }
        var wide = await big; var path = wide ?? await Art.File_(t.Poster, first: true);
        var tint = await Art.Tint(path);
        if (me != turn || asleep) return;
        Paint(tint); Cover(wide is null ? path : Page ? await Art.File_(t.Poster, first: true) : null); if (me != turn || asleep) return; Lay(path, wide is null);
    }
    void Cover(string? path)
    {
        if (path is null) { CoverArt.Source = null; Look.Show(Sleeve, false); Room(); return; }
        var now = CoverArt.Source; var img = new BitmapImage { DecodePixelType = DecodePixelType.Logical, DecodePixelHeight = 330, UriSource = new Uri(path) };
        if (now is null) CoverArt.Source = img; else { img.ImageOpened += (_, _) => { if (!asleep) CoverArt.Source = img; }; hold.Source = img; }        // the small picture stays until the sharp one is ready
        Look.Show(Sleeve, !Page || ActualWidth is 0 or > 900); Room();
    }
    readonly Image hold = new();                        // decodes a picture without showing it
    int layer;
    /// Fades the next picture in over the last. As a wash, a cover decoded at 24 pixels and stretched is a soft cloud of its colours, for almost no memory.
    void Lay(string? path, bool wash)
    {
        var (next, last) = backIsA ? (BackB, BackA) : (BackA, BackB); backIsA = !backIsA; var mine = ++layer;
        next.Source = path is null ? null : new BitmapImage { DecodePixelType = wash ? DecodePixelType.Physical : DecodePixelType.Logical, DecodePixelWidth = wash ? 24 : (int)Math.Clamp(ActualWidth, 640, 1280), UriSource = new Uri(path) };
        Fade(next, wash ? 0.55 : 1); if (!wash) Motion.Settle(Pics); Fade(last, 0, () => { if (mine == layer) last.Source = null; });
    }

    async Task Logo(Tile t, int me)
    {
        if (t.Logo is null) return;
        var url = (await Engine.Get("logo?key=" + Uri.EscapeDataString(t.Logo), Wire.Default.UrlAnswer))?.Url;
        if (me != turn || await Art.File_(url, first: true) is not { } path || !await Art.Readable(path) || me != turn || asleep) return;
        var img = new BitmapImage { DecodePixelType = DecodePixelType.Logical, DecodePixelWidth = 440 };
        img.ImageOpened += (_, _) => { if (me == turn) { Heading.Visibility = Visibility.Collapsed; Mark.Visibility = Visibility.Visible; if (Look.Motion) { Mark.Opacity = 0; Fade(Mark, 1); } } };
        Mark.Source = img; Mark.Visibility = Visibility.Visible; Mark.Opacity = Look.Motion ? 0 : 1; img.UriSource = new Uri(path);
    }

    static void Fade(UIElement el, double to, Action? then = null)
    {
        if (!Look.Motion) { el.Opacity = to; then?.Invoke(); return; }
        var a = new DoubleAnimation { To = to, Duration = TimeSpan.FromMilliseconds(520), EasingFunction = new CubicEase() };
        Storyboard.SetTarget(a, el); Storyboard.SetTargetProperty(a, "Opacity");
        var s = new Storyboard(); s.Children.Add(a); if (then is not null) s.Completed += (_, _) => then(); s.Begin();
    }

    void Paint(Color c)                                 // the page takes its colour from the picture
    {
        byte D(byte v, byte floor) => (byte)(floor + v * 0.085);
        var g = Color.FromArgb(255, D(c.R, 6), D(c.G, 6), D(c.B, 8));
        Color A(byte a) => Color.FromArgb(a, g.R, g.G, g.B);
        L0.Color = A(0xE6); L1.Color = A(0x99); L2.Color = A(0); B0.Color = A(0); B1.Color = A(0xD9); B2.Color = g;
        (Ground, Accent) = (g, c);
        var b = new SolidColorBrush(c); Eyebrow.Foreground = b; Why.Foreground = b;
        Dress(); Painted?.Invoke();
    }
    public void Dress()
    {
        if (Lead is null) return;
        var c = Accent; Lead.Background = new SolidColorBrush(c);
        Lead.Resources["ButtonBackgroundPointerOver"] = new SolidColorBrush(Color.FromArgb(225, c.R, c.G, c.B)); Lead.Resources["ButtonBackgroundPressed"] = new SolidColorBrush(Color.FromArgb(190, c.R, c.G, c.B));
        Lead.Foreground = new SolidColorBrush(Color.FromArgb(255, 11, 11, 14)); Lead.Resources["ButtonForegroundPointerOver"] = Lead.Resources["ButtonForegroundPressed"] = Lead.Foreground;
    }

    public void Sleep() { asleep = true; turn++; BackA.Source = BackB.Source = CoverArt.Source = Mark.Source = hold.Source = null; Strip.ItemsSource = null; Play(false); }
    public async Task Wake(List<Tile>? thumbs) { asleep = false; Strip.ItemsSource = thumbs; shownBack = shownLogo = "-"; if (shown is { } t) await Show(t, true); }
}
