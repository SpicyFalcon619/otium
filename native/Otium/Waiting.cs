using Microsoft.UI.Composition;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Hosting;
using Microsoft.UI.Xaml.Media;

namespace Otium;

/// What stands on a page until its titles are there: empty frames, each exactly where a cover will be, with a slow light that wanders through them.
/// An answer that comes at once shows none of it. The light is one opacity for every frame, run by Windows' compositor, not by the app.
public sealed partial class Waiting : UserControl
{
    const double Edge = 56; readonly Canvas on = new(); readonly DispatcherTimer soon = new() { Interval = TimeSpan.FromMilliseconds(160) }, long_ = new() { Interval = TimeSpan.FromSeconds(6) };
    readonly bool rows, text; string[] shapes; double wide, gap = 18; bool wanted;
    public event Action? Slow;                          // it takes longer than it should: the page may say so

    Waiting(bool rows, bool text, string[] shapes)
    {
        (this.rows, this.text, this.shapes) = (rows, text, shapes); Content = on; IsTabStop = false; IsHitTestVisible = false; Visibility = Visibility.Collapsed; HorizontalAlignment = HorizontalAlignment.Stretch; VerticalAlignment = VerticalAlignment.Top; HorizontalContentAlignment = HorizontalAlignment.Stretch;
        AutomationProperties.SetAccessibilityView(this, Microsoft.UI.Xaml.Automation.Peers.AccessibilityView.Raw);
        soon.Tick += (_, _) => { soon.Stop(); if (!wanted) return; Visibility = Visibility.Visible; UpdateLayout(); if (on.Children.Count == 0) { wide = ActualWidth; Lay(); } Motion.FadeIn(this, 320); }; long_.Tick += (_, _) => { long_.Stop(); if (wanted) Slow?.Invoke(); };
        SizeChanged += (_, e) => { if (Math.Abs(e.NewSize.Width - wide) < 1) return; wide = e.NewSize.Width; Lay(); }; Unloaded += (_, _) => { soon.Stop(); long_.Stop(); on.Children.Clear(); wide = 0; };
    }
    /// As many covers as the window has room for, spread the way the list spreads them.
    public static Waiting Grid(string shape, double gap = 18) => new(false, false, [shape]) { gap = gap };
    /// Rows with a heading, one for each shape.
    public static Waiting Rows(params string[] shapes) => new(true, false, shapes);
    /// The text of a page, and the rows under it.
    public static Waiting Page(params string[] shapes) => new(true, true, shapes);

    public void Form(params string[] to) { if (to.SequenceEqual(shapes)) return; shapes = to; if (on.Children.Count > 0) Lay(); }
    public void Show()
    {
        if (wanted) return; wanted = true; Motion.Rest(this); soon.Start(); long_.Start();
    }
    /// The answer is here: the frames go while the covers come.
    public void Done()
    {
        if (!wanted) return; wanted = false; soon.Stop(); long_.Stop(); if (Visibility == Visibility.Collapsed) return;
        void Gone() { if (wanted) return; Visibility = Visibility.Collapsed; on.Children.Clear(); wide = 0; }
        if (IsLoaded) Motion.Leave(this, 0, 0, Gone, 220); else Gone();
    }

    void Lay()
    {
        on.Children.Clear(); if (wide < 80) return; var tall = XamlRoot?.Size.Height ?? 900; double end;
        if (!rows)
        {
            // the same sums as the list's own layout, so nothing moves when the covers take their places
            double w = Tile.Broad(shapes[0]), h = Tile.Tall(shapes[0]) + (Tile.Bare(shapes[0]) ? 0 : 50); var many = Math.Max(1, (int)((wide + gap) / (w + gap))); var step = many > 1 && gap == 18 ? w + (wide - many * w) / (many - 1) : w + gap;
            var deep = Math.Clamp((int)Math.Ceiling((tall - 180) / (h + gap)), 1, 5); for (var y = 0; y < deep; y++) for (var x = 0; x < many; x++) Frame(shapes[0], x * step, y * (h + gap), x, y);
            end = deep * (h + gap);
        }
        else
        {
            double y = 0; var line = 0;
            if (text)
            {
                var room = Math.Min(720, wide * 0.55); Bar(Edge, 14, 120, 18, 0, 0); foreach (var part in new[] { 1, 0.94, 0.97, 0.62 }) { Bar(Edge, 52 + line * 26, room * part, 12, 1, line); line++; }
                if (wide > 980) for (var i = 0; i < 4; i++) { var at = Edge + (wide - 2 * Edge) * 0.66; Bar(at, 52 + i * 26, 84, 12, 5, i); Bar(at + 120, 52 + i * 26, 90 + i * 37 % 80, 12, 6, i); } y = 190; line = 3;
            }
            foreach (var s in shapes)
            {
                Bar(Edge, y + 9, 150 + line * 47 % 90, 16, 0, line); var x = 0; for (var at = Edge; at < wide; at += Tile.Broad(s) + 16) Frame(s, at, y + 46, x++, line); y += Tile.Tall(s) + (Tile.Bare(s) ? 0 : 50) + 22 + Row.Around; line += 2;
            }
            end = y;
        }
        on.Height = end;
    }
    static Brush Ink => Look.Ink(0x1C);
    void Bar(double x, double y, double w, double h, int col, int row) => Add(new Border { Width = w, Height = h, CornerRadius = new(h / 2), Background = Ink }, x, y, col, row);
    void Frame(string shape, double x, double y, int col, int row)
    {
        double w = Tile.Broad(shape), h = Tile.Tall(shape); var all = new Canvas { Width = w, Height = h, Children = { new Border { Width = w, Height = h, CornerRadius = new Tile { Shape = shape }.Corner, Background = Ink } } };
        if (!Tile.Bare(shape))
        {
            var mid = shape == "round"; void Word(double down, double part, double high) { var b = new Border { Width = w * part, Height = high, CornerRadius = new(high / 2), Background = Ink }; Canvas.SetTop(b, h + down); Canvas.SetLeft(b, mid ? (w - w * part) / 2 : 1); all.Children.Add(b); }
            Word(13, 0.56 + (col * 5 + row * 3) % 7 * 0.055, 11); Word(32, 0.3 + (col * 3 + row) % 5 * 0.06, 9);
        }
        Add(all, x, y, col, row);
    }
    void Add(UIElement e, double x, double y, int col, int row)
    {
        Canvas.SetLeft(e, x); Canvas.SetTop(e, y); on.Children.Add(e); Light(e, col, row);
    }
    /// The light reaches what is further right and further down a little later.
    public static void Light(UIElement e, int col, int row)
    {
        var v = ElementCompositionPreview.GetElementVisual(e); v.Opacity = 0.72f; if (!Look.Motion) return;
        var a = v.Compositor.CreateScalarKeyFrameAnimation(); var soft = v.Compositor.CreateCubicBezierEasingFunction(new(0.4f, 0), new(0.6f, 1)); a.InsertKeyFrame(0, 0.42f); a.InsertKeyFrame(0.22f, 1, soft); a.InsertKeyFrame(0.55f, 0.42f, soft); a.InsertKeyFrame(1, 0.42f);
        a.Duration = TimeSpan.FromMilliseconds(2400); a.IterationBehavior = AnimationIterationBehavior.Forever; a.DelayTime = TimeSpan.FromMilliseconds(col * 95 + row * 150); a.DelayBehavior = AnimationDelayBehavior.SetInitialValueBeforeDelay; v.StartAnimation("Opacity", a);
    }
}

/// How far something has come. It glides from where it stands to where it should be, and never starts over.
public sealed partial class Gauge : UserControl
{
    readonly Border fill = new() { CornerRadius = new(3), Background = Prefs.Brush }; double share; bool placed;
    public Gauge()
    {
        Height = 6; IsTabStop = false; HorizontalContentAlignment = HorizontalAlignment.Stretch; Content = new Grid { Height = 6, CornerRadius = new(3), Background = Look.Ink(0x1F), Children = { fill } }; ElementCompositionPreview.SetIsTranslationEnabled(fill, true); fill.Opacity = 0;
        SizeChanged += (_, _) => Put(0);
    }
    /// The first place is taken at once. After that it arrives about when the next news does, so the movement does not stop in between.
    public void To(double to, int ms = 800) { to = Math.Clamp(to, 0, 1); if (placed && Math.Abs(to - share) < 0.0001) return; share = to; Put(placed ? ms : 0); }
    void Put(int ms)
    {
        if (ActualWidth < 1) return; placed = true; fill.Opacity = share > 0 ? 1 : 0; var x = (float)((share - 1) * ActualWidth); var v = ElementCompositionPreview.GetElementVisual(fill);
        if (ms == 0 || !Look.Motion) { v.StopAnimation("Translation.X"); v.Properties.InsertVector3("Translation", new(x, 0, 0)); return; }
        var a = v.Compositor.CreateScalarKeyFrameAnimation(); a.InsertKeyFrame(1, x, v.Compositor.CreateLinearEasingFunction()); a.Duration = TimeSpan.FromMilliseconds(ms); v.StartAnimation("Translation.X", a);
    }
}
