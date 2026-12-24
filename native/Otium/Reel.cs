using System.Numerics;
using Microsoft.UI.Composition;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Hosting;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;

namespace Otium;

/// A strip of covers that runs past and comes to rest on one of them. One number moves, the place on the strip; Windows' compositor derives every cover's
/// place, size and brightness from it, so nothing of this runs on the app's thread.
public sealed partial class Reel : UserControl
{
    const double Gap = 20; const int Side = 6;          // covers that stay on either side of the one in the middle
    sealed record Card(Tile T, Grid El, TextBlock Name, Image Img, bool Tall)
    {
        /// The name is only there as long as the picture is not: a cover at the side is half clear, and it would shine through.
        public void Wear(ImageSource? pic) => Look.Wear(Img, Name, pic, Tall);
    }
    readonly Canvas strip = new(); readonly Grid root = new() { Background = Look.Ink(0) }; readonly Button middle = new() { Style = Look.Of("TileButton"), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, UseSystemFocusVisuals = true, FocusVisualMargin = new(-7), CornerRadius = new(12) };
    readonly CompositionPropertySet at; readonly Compositor engine; List<Card> all = []; double high = 279; bool square; int turn;
    double Wide => square ? high * 0.86 : high * 2 / 3; double High => square ? Wide : high; double Step => Wide + Gap;
    public int Here { get; private set; }
    public Tile? Now => Here < all.Count ? all[Here].T : null;
    public UIElement? Cover => Here < all.Count ? all[Here].El : null;
    public bool Running { get; private set; }
    public event Action? Chosen;                        // the one in the middle was clicked

    public Reel()
    {
        engine = ElementCompositionPreview.GetElementVisual(strip).Compositor; at = engine.CreatePropertySet(); at.InsertScalar("X", 0); at.InsertScalar("C", 700);
        middle.Content = new Border { Background = Look.Ink(0) }; middle.Click += (_, _) => { if (!Running) Chosen?.Invoke(); }; root.Children.Add(strip); root.Children.Add(middle); Content = root;
        ElementCompositionPreview.SetIsTranslationEnabled(strip, true); var go = engine.CreateExpressionAnimation("Vector3(p.C - p.X, 0, 0)"); go.SetReferenceParameter("p", at); ElementCompositionPreview.GetElementVisual(strip).StartAnimation("Translation", go);
        SizeChanged += (_, e) => { at.InsertScalar("C", (float)(e.NewSize.Width / 2)); root.Clip = new RectangleGeometry { Rect = new(0, -40, e.NewSize.Width, e.NewSize.Height + 80) }; };
    }

    /// How tall a cover is. The one in the middle is a little larger.
    public void Fit(double cover) { if (Math.Abs(cover - high) < 1) return; high = cover; Room(); if (all.Count > 0) { var was = all.Select(c => (c.T, (ImageSource?)c.Img.Source)).ToList(); Lay(was, Here); } }
    void Room() { Height = Math.Round(High * 1.16); (middle.Width, middle.Height) = (Wide * 1.12, High * 1.12); }

    void Lay(List<(Tile T, ImageSource? Picture)> tiles, int here)
    {
        turn++; Running = false; strip.Children.Clear(); all = []; Here = here; at.StopAnimation("X"); at.InsertScalar("X", (float)(here * Step)); var up = (Height - High) / 2;
        for (var i = 0; i < tiles.Count; i++)
        {
            var (t, pic) = tiles[i]; var img = new Image { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            var name = new TextBlock { Text = t.Title, FontFamily = Look.Poster, FontSize = 25, LineHeight = 26, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap, MaxLines = 5, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new(14, 0, 12, 16), VerticalAlignment = VerticalAlignment.Bottom };
            var el = new Grid { Width = Wide, Height = High, CornerRadius = new(10), Background = t.Paint, RequestedTheme = ElementTheme.Dark, IsHitTestVisible = false, Children = { name, img } };
            Canvas.SetLeft(el, i * Step - Wide / 2); Canvas.SetTop(el, up); strip.Children.Add(el); var card = new Card(t, el, name, img, !square); card.Wear(pic); all.Add(card);
            var v = ElementCompositionPreview.GetElementVisual(el); v.CenterPoint = new((float)Wide / 2, (float)High / 2, 0); static string N(double v) => v.ToString(System.Globalization.CultureInfo.InvariantCulture); var off = $"({N(i * Step)} - p.X) / {N(Step)}"; var far = $"Abs({off})";
            ElementCompositionPreview.SetIsTranslationEnabled(el, true); var aside = engine.CreateExpressionAnimation($"Vector3({N(Wide * 0.11)} * Clamp({off}, -1, 1), 0, 0)"); aside.SetReferenceParameter("p", at); v.StartAnimation("Translation", aside);       // the one in the middle is larger, so the others make room
            var size = engine.CreateExpressionAnimation($"Vector3(0.9 + 0.22 * Max(0, 1 - {far}), 0.9 + 0.22 * Max(0, 1 - {far}), 1)"); size.SetReferenceParameter("p", at); v.StartAnimation("Scale", size);
            var light = engine.CreateExpressionAnimation($"Clamp(1.12 - 0.24 * {far}, 0.05, 1)"); light.SetReferenceParameter("p", at); v.StartAnimation("Opacity", light);
        }
        AutomationProperties.SetName(middle, Now?.Title ?? "");
    }
    /// Empty frames with a light in them, for as long as nobody knows what will stand there.
    public void Blank(bool square)
    {
        this.square = square; Room(); Lay([.. Enumerable.Range(0, Side * 2 + 1).Select(_ => (new Tile(), (ImageSource?)null))], Side); middle.IsEnabled = false; var n = 0;
        foreach (var c in all) { c.El.Background = null; var pane = new Border { Background = new SolidColorBrush(Windows.UI.Color.FromArgb(0x24, 255, 255, 255)) }; c.El.Children.Insert(0, pane); Waiting.Light(pane, n++, 0); }
    }
    /// Shows these, at rest.
    public void Show(List<Tile> tiles, bool square, int here = Side - 1)
    {
        middle.IsEnabled = true; this.square = square; Room(); Lay([.. tiles.Select(t => (t, (ImageSource?)null))], Math.Min(here, Math.Max(0, tiles.Count - 1))); _ = Pictures(turn, 0, Here); if (IsLoaded) Motion.FadeIn(this, 260);
    }
    async Task Pictures(int me, int from, int first)
    {
        // The middle one first, then outward from it, then the rest in the order they come by.
        var order = Enumerable.Range(from, all.Count - from).OrderBy(i => Math.Abs(i - first) < 5 ? Math.Abs(i - first) : 10 + i).ToList(); var mine = all;
        await Task.WhenAll(order.Select(async i =>
        {
            var c = mine[i]; if (c.Img.Source is not null) return; var path = await Art.File_(c.T.Cover, () => me == turn, i == first); if (path is null || me != turn) return;
            var pic = new BitmapImage { DecodePixelType = DecodePixelType.Logical, DecodePixelWidth = (int)(Wide * 1.12), UriSource = new Uri(path) }; if (Running && i < Here - Side) return; c.Wear(pic); if (!Running) Motion.FadeIn(c.Img, 200);
        }));
    }

    /// Runs on through these and stops at one. True when it got there, false when something else came in between.
    public async Task<bool> Run(List<Tile> next, int stop, bool square)
    {
        if (next.Count == 0) return false; middle.IsEnabled = true; var same = all.Count > 0 && this.square == square && !Running;
        if (!same) { this.square = square; Room(); }
        // What is on the screen stays there as the beginning of the new strip, so nothing jumps.
        var head = same ? all.Skip(Math.Max(0, Here - Side)).Take(Math.Min(Side, Here) + Side + 1).Select(c => (c.T, (ImageSource?)c.Img.Source)).ToList() : []; var from = same ? Math.Min(Side, Here) : 0;
        Lay([.. head, .. next.Select(t => (t, (ImageSource?)null))], from); var end = head.Count + stop; var me = turn; var pictures = Pictures(me, head.Count, end);
        if (!Look.Motion) { Here = end; at.InsertScalar("X", (float)(end * Step)); Motion.FadeIn(this); Rest(me); return true; }
        Running = true; await Task.Delay(120); if (me != turn) return false;
        var a = engine.CreateScalarKeyFrameAnimation(); a.InsertKeyFrame(0.88f, (float)((end + 0.13) * Step), engine.CreateCubicBezierEasingFunction(new(0.2f, 0.22f), new(0.12f, 1))); a.InsertKeyFrame(1, (float)(end * Step), engine.CreateCubicBezierEasingFunction(new(0.45f, 0), new(0.3f, 1))); a.Duration = TimeSpan.FromMilliseconds(3300);
        var there = new TaskCompletionSource(); var batch = engine.CreateScopedBatch(CompositionBatchTypes.Animation); at.StartAnimation("X", a); batch.End(); batch.Completed += (_, _) => there.TrySetResult(); Here = end;
        await Task.WhenAny(there.Task, Task.Delay(4200)); if (me != turn) return false; at.StopAnimation("X"); at.InsertScalar("X", (float)(end * Step)); Running = false; Rest(me); return true;
    }
    /// Covers nobody can see any more give their memory back.
    void Rest(int me)
    {
        if (me != turn) return; for (var i = 0; i < all.Count; i++) if (Math.Abs(i - Here) > Side) { all[i].Img.Source = null; Look.Show(all[i].El, false); }
        AutomationProperties.SetName(middle, Now?.Title ?? "");
    }
    public void Sleep() { turn++; Running = false; at.StopAnimation("X"); at.InsertScalar("X", (float)(Here * Step)); foreach (var c in all) c.Img.Source = null; }
    public void Wake() { Rest(turn); _ = Again(); async Task Again() { var me = turn; foreach (var i in Enumerable.Range(0, all.Count).Where(i => Math.Abs(i - Here) <= Side)) { var c = all[i]; var pic = await Art.Load(c.T.Cover, (int)(Wide * 1.12), () => me == turn); if (me != turn) return; if (c.Img.Source is null) c.Wear(pic); } } }
}
