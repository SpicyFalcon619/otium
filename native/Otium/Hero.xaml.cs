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
    bool backIsA, asleep; int turn; string? shownBack, shownLogo, shownPoster;
    Tile? shown;
    public Color Ground { get; private set; } = Prefs.Light ? Prefs.Room : Prefs.Dark;       // behind the picture and its words, and the page below it: the one melts into the other
    public Color Accent { get; private set; } = Color.FromArgb(255, 205, 205, 214);
    public Color Tone => Prefs.On(Accent);              // the same colour on the page
    public event Action? Painted;
    public UIElementCollection Buttons => Bar.Children;
    public Button? Lead;                                // the button that takes the colour of the picture

    public Hero()
    {
        InitializeComponent(); Root.RequestedTheme = Prefs.Theme;
        Veils(Ground);
        SizeChanged += (_, e) => { if (Prefs.Light) Beside(e.NewSize.Width); Room(); Root.Clip = new RectangleGeometry { Rect = new(0, 0, e.NewSize.Width, e.NewSize.Height) }; };
    }
    /// The pencil on the cover of a title's page, there while the mouse is on it. Everybody else has the same thing as a button beside the others.
    Action? change; public Action? Change { get => change; set { change = value; Look.Show(Pencil, value is not null); } }
    void OnPencil(object s, RoutedEventArgs e) => change?.Invoke();
    void OnCover(object s, Microsoft.UI.Xaml.Input.PointerRoutedEventArgs e) => Hover(1);
    void OnCoverLeft(object s, Microsoft.UI.Xaml.Input.PointerRoutedEventArgs e) => Hover(0);
    void Hover(double to) { if (!Look.Motion) { Pencil.Opacity = to; return; } var a = new DoubleAnimation { To = to, Duration = TimeSpan.FromMilliseconds(160) }; Storyboard.SetTarget(a, Pencil); Storyboard.SetTargetProperty(a, "Opacity"); var s = new Storyboard(); s.Children.Add(a); s.Begin(); }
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
            p.Children.Add(Look.Caps(s.Value, 36));
            p.Children.Add(new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { new TextBlock { Text = s.Label, FontSize = 13, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }, new TextBlock { Text = s.Text, FontSize = 12, Opacity = 0.7 } } }); Numbers.Children.Add(p);
        }
    }

    /// Music: the record in its sleeve. It comes out and turns while you listen.
    public void Record(Color label)
    {
        if (Disc.Children.Count > 0) return;
        Disc.Width = Disc.Height = 306; Disc.Margin = new(0, 0, 12, 0); Look.Record(Disc, 306, label, Ground);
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
        var dressed = same && !Art.Same(t.Poster, shownPoster); shownPoster = t.Poster;
        if (same && (!dressed || !Page && t.Back is not null)) return;
        if (same && t.Back is not null) { var of = turn; if (await Art.File_(t.Poster, first: true) is { } worn && of == turn && !asleep) { Cover(worn); Motion.Pop(CoverBox); } return; }        // only its cover is another one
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
    /// Light laid over a whole picture makes it pale. So in the light theme it stands a little to the right and is clear where the words end; it runs up behind the bar and melts away on every side, as in the dark.
    void Beside(double w)
    {
        Pics.Margin = new(Math.Round(w * 0.14), 0, 0, 0); Aside.Fill = Prefs.Melt(Ground, false, (0.2, Math.Clamp(640 / Math.Max(w, 1), 0.34, 0.7) + 0.27, 1, 0));
    }
    int layer;
    /// Fades the next picture in over the last. As a wash, a cover decoded at 24 pixels and stretched is a soft cloud of its colours, for almost no memory.
    void Lay(string? path, bool wash)
    {
        var (next, last) = backIsA ? (BackB, BackA) : (BackA, BackB); backIsA = !backIsA; var mine = ++layer;
        next.Source = path is null ? null : wash ? new BitmapImage { DecodePixelType = DecodePixelType.Physical, DecodePixelWidth = 24, UriSource = new Uri(path) } : Art.Fill(path, Math.Clamp(ActualWidth, 640, 1280), Math.Clamp(ActualHeight, 360, 720));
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
        if (Prefs.Plain) c = Prefs.Read(Prefs.Now.Accent);
        (Ground, Accent) = (Prefs.Ground(c), c); Veils(Ground);
        var b = new SolidColorBrush(Prefs.On(c, 6.5)); Eyebrow.Foreground = b; Why.Foreground = b;
        Dress(); Painted?.Invoke();
    }
    void Veils(Color g)                                 // the colour of the page, laid over the picture where the words and the bar stand and where the page begins
    {
        Color A(byte a) => Color.FromArgb(a, g.R, g.G, g.B); Root.Background = new SolidColorBrush(g);
        if (Prefs.Light) { Beside(ActualWidth); Fall.Fill = Prefs.Melt(g, true, (0, 0.34, 0.95, 0), (0.62, 1, 0, 1)); return; }
        (L0.Color, L1.Color, L2.Color) = (A(0xE6), A(0x99), A(0)); (B0.Color, B1.Color, B2.Color) = (A(0), A(0xD9), g);
    }
    public void Dress()
    {
        if (Lead is null) return;
        (Lead.Background, Lead.Foreground) = Prefs.Lead(Accent);
    }

    public void Sleep() { asleep = true; turn++; BackA.Source = BackB.Source = CoverArt.Source = Mark.Source = hold.Source = null; Strip.ItemsSource = null; Play(false); }
    public async Task Wake(List<Tile>? thumbs) { asleep = false; Strip.ItemsSource = thumbs; shownBack = shownLogo = "-"; if (shown is { } t) await Show(t, true); }
}
