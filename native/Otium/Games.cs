using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.System;
using Windows.UI;

namespace Otium;

/// What the games look like around the edges: a dark room in both themes, the name of the game at the left, how far you are at the right.
public abstract partial class GameView : UserControl, IScreen
{
    protected readonly Grid root = new(), floor = new(), room = new() { Margin = new(56, 62, 56, 34) }; protected bool asleep; protected int turn;
    protected readonly TextBlock title = new() { FontFamily = Look.Poster, FontSize = 54 }, state = new() { FontSize = 15, Opacity = 0.86, VerticalAlignment = VerticalAlignment.Center }, message = new() { FontSize = 17, TextWrapping = TextWrapping.Wrap, MaxWidth = 520, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, TextAlignment = TextAlignment.Center };
    protected readonly StackPanel right = new() { Orientation = Orientation.Horizontal, Spacing = 18, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center }, left = new() { Orientation = Orientation.Horizontal, Spacing = 20 };
    protected readonly Grid field = new(); readonly StackPanel pips = new() { Orientation = Orientation.Horizontal, Spacing = 4, VerticalAlignment = VerticalAlignment.Center };
    public Color Ground { get; protected set; } = Prefs.Dark;
    public bool Night => true;
    public double Down => 0;
    public event Action? Moved;

    protected GameView(string name)
    {
        RequestedTheme = ElementTheme.Dark; title.Text = name; root.Background = new SolidColorBrush(Ground); room.RowDefinitions.Add(new() { Height = GridLength.Auto }); room.RowDefinitions.Add(new());
        left.Children.Add(title); right.Children.Add(state); right.Children.Add(pips); var head = new Grid { Children = { left, right } }; Grid.SetRow(field, 1); room.Children.Add(head); room.Children.Add(field); root.Children.Add(floor); root.Children.Add(room); root.Children.Add(message); Content = root;
    }
    /// Which section it is played with.
    protected void Kinds(List<Choice> all, string now, Action<string> to, string? any = null)
    {
        if (all.Count + (any is null ? 0 : 1) < 2) return; var b = new ComboBox { Height = 36, CornerRadius = new(18), Padding = new(16, 0, 0, 0), FontSize = 13.5, MinWidth = 120, BorderThickness = new(0), VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 8, 0, 0) }; AutomationProperties.SetName(b, "With what");
        if (any is not null) b.Items.Add(new ComboBoxItem { Content = any, Tag = "" }); foreach (var k in all) b.Items.Add(new ComboBoxItem { Content = k.Label, Tag = k.Value }); b.SelectedIndex = Math.Max(0, all.FindIndex(k => k.Value == now) + (any is null ? 0 : 1)); b.SelectionChanged += (_, _) => to((b.SelectedItem as ComboBoxItem)?.Tag as string ?? ""); left.Children.Add(b);
    }
    /// Small bars: how many of these are behind you.
    protected void Pips(int done, int all, Func<int, Brush?>? paint = null)
    {
        pips.Children.Clear(); for (var i = 0; i < all; i++) pips.Children.Add(new Border { Width = all > 10 ? 14 : 22, Height = 4, CornerRadius = new(2), Background = paint?.Invoke(i) ?? (i < done ? Prefs.Lamp : Look.Ink(0x2E)) });
        foreach (var b in pips.Children.OfType<Border>()) if (Prefs.Light && b.Background is SolidColorBrush { Color: { A: < 255 } }) b.Background = new SolidColorBrush(Color.FromArgb(0x2E, 255, 255, 255));
    }
    protected void Shade(Color c) { Ground = Prefs.Under(c); root.Background = new SolidColorBrush(Ground); Moved?.Invoke(); }
    protected static SolidColorBrush White(byte a) => new(Color.FromArgb(a, 255, 255, 255));
    /// What stands at the end of a game: big words in the middle, and what to do next. In a low window it scrolls.
    protected StackPanel Close(params UIElement[] all) { var p = new StackPanel { Spacing = 14, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }; foreach (var e in all) p.Children.Add(e); field.Children.Clear(); p.Margin = new(56, 0, 56, 4); p.HorizontalAlignment = HorizontalAlignment.Stretch;
        field.Children.Add(new ScrollViewer { Content = p, Margin = new(-56, 0, -56, -30), VerticalScrollBarVisibility = ScrollBarVisibility.Auto, HorizontalScrollMode = ScrollMode.Disabled }); Motion.Cascade(p.Children, 0, 22, 60); return p; }
    protected static StackPanel Buttons(params Button[] all) { var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, HorizontalAlignment = HorizontalAlignment.Center, Margin = new(0, 8, 0, 0) }; foreach (var b in all) p.Children.Add(b); return p; }
    public virtual bool Key(VirtualKey k) => false;
    public virtual void Land() { }
    public Task Fresh() => Task.CompletedTask;
    public abstract void Sleep();
    public abstract void Wake();
}

/// This or that: two of your titles meet, one goes on, until one is left.
public sealed partial class DuelView : GameView
{
    readonly List<Choice> kinds; string kind; List<Tile> all = [], here = [], on = []; int at; bool square, busy; Tile? won; readonly Stack<(List<Tile>, List<Tile>, int)> before = new(); readonly List<(Tile Out, Tile By)> lost = [];
    readonly Grid pair = new() { ColumnSpacing = 0 }; readonly Button undo; Button?[] sides = [null, null]; double size = 420;

    public DuelView(List<Choice> kinds) : base("This or that")
    {
        this.kinds = kinds; kind = kinds.FirstOrDefault()?.Value ?? "movie"; Kinds(kinds, kind, v => { kind = v; _ = Start(); }); pair.ColumnDefinitions.Add(new()); pair.ColumnDefinitions.Add(new()); floor.ColumnDefinitions.Add(new()); floor.ColumnDefinitions.Add(new());
        undo = Look.Button("Take the last one back", "Small", Undo); undo.HorizontalAlignment = HorizontalAlignment.Center; undo.VerticalAlignment = VerticalAlignment.Bottom; SizeChanged += (_, e) => { var to = Math.Clamp(e.NewSize.Height - 330, 210, 520); if (Math.Abs(to - size) < 2) return; size = to; if (won is null && here.Count > 0 && !busy) Pair(false); else if (won is not null) End(false); }; _ = Start();
    }
    async Task Start()
    {
        var me = ++turn; busy = true; field.Children.Clear(); before.Clear(); lost.Clear(); won = null; message.Text = ""; Pips(0, 0); state.Text = "";
        var d = await Engine.Get("duel?kind=" + kind, Wire.Default.SpinData); if (me != turn) return; busy = false; if (d is not { Tiles.Count: >= 4 }) { message.Text = d?.Empty ?? "The app's engine did not answer. Try again."; return; }
        square = d.Shape == "square"; all = d.Tiles; (here, on, at) = ([.. all], [], 0); field.Children.Add(pair); field.Children.Add(undo); Pair(true); Land();
        foreach (var t in all.Skip(2)) { if (me != turn) return; await Art.File_(t.Cover, () => me == turn); }
    }
    static string Round(int left) => left switch { 2 => "The final", 4 => "Semifinals", 8 => "Quarterfinals", _ => $"Round of {left}" };
    async void Pair(bool enter)
    {
        var me = turn; pair.Children.Clear(); floor.Children.Clear(); Look.Show(undo, before.Count > 0); state.Text = Round(here.Count); Pips(at / 2, here.Count / 2);
        for (var i = 0; i < 2; i++)
        {
            var n = i; var t = here[at + i]; double w = square ? size * 0.86 : size * 2 / 3, h = square ? w : size;
            var img = new Image { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            var name = new TextBlock { Text = t.Title, FontFamily = Look.Poster, FontSize = 34, LineHeight = 35, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap, Margin = new(20), VerticalAlignment = VerticalAlignment.Bottom }; var cover = new Grid { Width = w, Height = h, CornerRadius = new(12), Background = t.Paint, Children = { name, img } };
            var b = new Button { Style = Look.Of("TileButton"), UseSystemFocusVisuals = true, FocusVisualMargin = new(-10), CornerRadius = new(14), HorizontalAlignment = i == 0 ? HorizontalAlignment.Right : HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center, Margin = new(i == 0 ? 0 : 44, 0, i == 0 ? 44 : 0, 26),
                Content = new StackPanel { Width = w, Children = { cover, new TextBlock { Text = t.Title, FontSize = 18, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextAlignment = TextAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new(0, 16, 0, 0) }, new TextBlock { Text = t.Sub ?? "", FontSize = 14, Opacity = 0.74, TextAlignment = TextAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new(0, 3, 0, 0) } } } };
            AutomationProperties.SetName(b, t.Title); ToolTipService.SetToolTip(b, i == 0 ? "The left arrow takes this one" : "The right arrow takes this one"); b.Click += (_, _) => _ = Take(n); b.PointerEntered += (_, _) => { if (!busy) Motion.Spring(b, 1.025f); }; b.PointerExited += (_, _) => { if (!busy) Motion.Spring(b, 1); }; Look.Press(b); Grid.SetColumn(b, i); pair.Children.Add(b); sides[i] = b;
            var far = new Image { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Opacity = 0.42, IsHitTestVisible = false }; var half = new Grid { Children = { far } }; Grid.SetColumn(half, i); floor.Children.Add(half); half.SizeChanged += (_, e) => half.Clip = new RectangleGeometry { Rect = new(0, 0, e.NewSize.Width, e.NewSize.Height) };
            if (enter) { Motion.Enter(b, i == 0 ? -60 : 60, 0, 0, 420); Motion.FadeIn(half, 500); } _ = Picture(); async Task Picture() { var p = await Art.Load(t.Cover, (int)w); if (me != turn || asleep) return; Look.Wear(img, name, p, !square); Motion.FadeIn(img, 180); far.Source = await Art.Load(t.Cover, 12); }
        }
        var or = Look.Caps("or", 30); or.HorizontalAlignment = HorizontalAlignment.Center; or.Opacity = 0.7; or.Margin = new(0, -52, 0, -6); Grid.SetColumnSpan(or, 2); pair.Children.Add(or);
        floor.Children.Add(Dusk(0xB0, 0x58, 0xE0)); await Task.CompletedTask;
    }
    /// Darkness over the picture behind, so the words on it can be read whatever its colours.
    static Microsoft.UI.Xaml.Shapes.Rectangle Dusk(byte top, byte middle, byte end)
    {
        var r = new Microsoft.UI.Xaml.Shapes.Rectangle { IsHitTestVisible = false, Fill = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(0, 1), GradientStops = { new() { Color = Color.FromArgb(top, 11, 11, 14), Offset = 0 }, new() { Color = Color.FromArgb(middle, 11, 11, 14), Offset = 0.45 }, new() { Color = Color.FromArgb(end, 11, 11, 14), Offset = 1 } } } }; Grid.SetColumnSpan(r, 2); return r;
    }
    async Task Take(int side)
    {
        if (busy || won is not null || at + 1 >= here.Count) return; busy = true; var me = turn; before.Push(([.. here], [.. on], at)); var (yes, no) = (here[at + side], here[at + 1 - side]); on.Add(yes); lost.Add((no, yes)); at += 2;
        if (sides[side] is { } a && sides[1 - side] is { } b) { a.IsHitTestVisible = b.IsHitTestVisible = false; Motion.Spring(a, 1.06f, 0.5f); Motion.Leave(b, side == 0 ? 50 : -50, 0, () => b.Opacity = 0, 220); if (Look.Motion) await Task.Delay(430); } if (me != turn) return;
        if (at >= here.Count) (here, on, at) = (on, [], 0); busy = false; if (here.Count == 1) { won = here[0]; await Engine.Post("fun", new Ask { Op = "winner", Id = won.Id, Kind = won.Kind }); MainWindow.Now.Changed(this); End(true); return; } Pair(true); Land();
    }
    void Undo() { if (busy || before.Count == 0) return; (here, on, at) = before.Pop(); lost.RemoveAt(lost.Count - 1); Pair(true); Land(); }
    async void End(bool enter)
    {
        if (won is not { } t) return; var me = turn; double h = Math.Min(size, 400), w = square ? h : h * 2 / 3; state.Text = ""; Pips(0, 0); var img = new Image { HorizontalAlignment = HorizontalAlignment.Center }; var name = new TextBlock { Text = t.Title, FontFamily = Look.Poster, FontSize = 30, LineHeight = 31, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap, Margin = new(18), VerticalAlignment = VerticalAlignment.Bottom };
        var beaten = lost.Where(l => l.By == t).Select(l => l.Out.Title).Reverse().ToList(); var cover = new Button { Style = Look.Of("TileButton"), UseSystemFocusVisuals = true, FocusVisualMargin = new(-7), CornerRadius = new(12), HorizontalAlignment = HorizontalAlignment.Center, Content = new Grid { Width = w, Height = h, CornerRadius = new(12), Background = t.Paint, Children = { name, img } } }; AutomationProperties.SetName(cover, t.Title); cover.Click += (_, _) => MainWindow.Now.Page(t, cover);
        Button love = null!; love = Look.Button("Make it a favourite", "Act", async () => { love.IsEnabled = false; if (await Engine.Post("do", new Ask { Op = "set", Id = t.Id, Favorite = true }) is { Ok: true }) { love.Content = "One of your favourites"; MainWindow.Now.Changed(this); } else { love.IsEnabled = true; MainWindow.Now.Say("That did not work. Try again."); } });
        var again = Look.Button("Play again", "Lead", () => _ = Start());
        Close(cover, new TextBlock { Text = $"{t.Title} wins", FontFamily = Look.Poster, FontSize = 46, LineHeight = 48, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextAlignment = TextAlignment.Center, TextWrapping = TextWrapping.Wrap, MaxWidth = 900, Margin = new(0, 8, 0, -8) },
            new TextBlock { Text = $"It beat {(beaten.Count > 1 ? string.Join(", ", beaten.Take(beaten.Count - 1)) + " and " + beaten[^1] : beaten.FirstOrDefault())}.", FontSize = 15, Opacity = 0.84, TextAlignment = TextAlignment.Center, TextWrapping = TextWrapping.Wrap, MaxWidth = 640 }, Buttons(again, Look.Button("Open its page", "Act", () => MainWindow.Now.Page(t, cover)), love)); again.Focus(FocusState.Programmatic);
        floor.Children.Clear(); var p = await Art.Load(t.Cover, (int)w); if (me != turn || asleep) return; Look.Wear(img, name, p, !square); if (enter) Motion.Pop(cover); Shade(await Art.Tint(await Art.File_(t.Cover)));
        var far = new Image { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Opacity = 0.3, Source = await Art.Load(t.Cover, 14) }; Grid.SetColumnSpan(far, 2); if (me == turn && won == t) { floor.Children.Clear(); floor.Children.Add(far); floor.Children.Add(Dusk(0xB0, 0x40, 0x90)); Motion.FadeIn(far, 700); }
    }
    public override bool Key(VirtualKey k)
    {
        if (won is not null || here.Count == 0 || k is not (VirtualKey.Left or VirtualKey.Right)) return false; if (Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(XamlRoot) is ComboBox) return false; _ = Take(k == VirtualKey.Left ? 0 : 1); return true;
    }
    public override void Land() => sides[0]?.Focus(FocusState.Programmatic);
    public override void Sleep() { if (asleep) return; asleep = true; foreach (var i in floor.Children.OfType<Image>()) i.Source = null; pair.Children.Clear(); floor.Children.Clear(); }
    public override void Wake() { if (!asleep) return; asleep = false; busy = false; if (won is not null) End(false); else if (here.Count > 0) Pair(false); }
}

/// Guess it: a scene that slowly clears. Guess the song: thirty seconds of one. The sooner you know, the more it is worth.
public sealed partial class QuizView : GameView
{
    const int Worth = 5; readonly bool song; string kind = ""; List<Round> rounds = []; readonly List<int> got = []; int at = -1, worth = Worth; bool open; long next;
    readonly DispatcherTimer clock = new() { Interval = TimeSpan.FromMilliseconds(100) }; readonly Grid frame = new() { CornerRadius = new(14), Background = White(0x12), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center }, answers = new() { ColumnSpacing = 12, RowSpacing = 12, HorizontalAlignment = HorizontalAlignment.Center };
    readonly Image under = Pic(), over = Pic(), sleeve = Pic(); readonly Grid disc = new() { Width = 306, Height = 306, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }, box = new() { CornerRadius = new(10), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly StackPanel left5 = new() { Orientation = Orientation.Horizontal, Spacing = 5, VerticalAlignment = VerticalAlignment.Center }; readonly TextBlock says = new() { FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center };
    static Image Pic() => new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };

    public QuizView(bool song, List<Choice> kinds) : base(song ? "Guess the song" : "Guess it")
    {
        this.song = song; if (!song) Kinds(kinds, "", v => { kind = v; _ = Start(); }, "Anything"); for (var i = 0; i < 2; i++) { answers.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); answers.RowDefinitions.Add(new() { Height = GridLength.Auto }); }
        field.RowDefinitions.Add(new()); field.RowDefinitions.Add(new() { Height = GridLength.Auto }); field.RowDefinitions.Add(new() { Height = GridLength.Auto }); clock.Tick += (_, _) => Tick(); SizeChanged += (_, e) => Fit(e.NewSize.Width, e.NewSize.Height); Fit(1400, 860);
        if (song) { Look.Record(disc, 306, Color.FromArgb(255, 255, 180, 84), Prefs.Dark); frame.Background = null; frame.CornerRadius = new(0); box.Children.Add(sleeve); frame.Children.Add(disc); frame.Children.Add(box); } else { frame.Children.Add(under); frame.Children.Add(over); }
        Unloaded += (_, _) => { clock.Stop(); turn++; }; _ = Start();
    }
    void Fit(double w, double h) { var tall = Math.Clamp(h - 62 - 80 - 210 - 34, 180, 620); var wide = Math.Min(w - 112, tall * 16 / 9); (frame.Width, frame.Height) = song ? (Math.Max(tall, 306), tall) : (wide, wide * 9 / 16); answers.Width = Math.Min(w - 112, Math.Max(760, frame.Width)); (box.Width, box.Height) = (Math.Min(tall, 306) * 0.72, Math.Min(tall, 306) * 0.72); disc.RenderTransformOrigin = new(0.5, 0.5); }

    async Task Start()
    {
        var me = ++turn; clock.Stop(); Sound.Stop(); field.Children.Clear(); got.Clear(); rounds = []; at = -1; open = false; Pips(0, 0); state.Text = ""; message.Text = song ? "Finding ten songs" : "Choosing ten scenes"; Shade(Prefs.Read("#8A8A98"));
        var d = await Engine.Get(song ? "songs?" : "quiz?kind=" + kind, Wire.Default.QuizData); if (me != turn) return; if (d is not { Rounds.Count: > 0 }) { message.Text = d?.Empty ?? "The app's engine did not answer. Try again."; return; }
        message.Text = ""; rounds = d.Rounds; Grid.SetRow(frame, 0); Grid.SetRow(answers, 2); var line = new Grid { HorizontalAlignment = HorizontalAlignment.Center, Height = 46, Children = { new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14, Children = { left5, says } } } }; Grid.SetRow(line, 1); foreach (var e in new UIElement[] { frame, line, answers }) { if (VisualTreeHelper.GetParent(e) is Panel p) p.Children.Remove(e); field.Children.Add(e); } _ = Next();
    }
    async Task Next()
    {
        var me = ++turn; Sound.Stop(); if (++at >= rounds.Count) { End(); return; } var r = rounds[at]; open = false; worth = Worth; Score(); if (!song) { over.Source = under.Source = null; frame.Background = White(0x12); } says.Text = song ? "Listen" : ""; Left(); Answers(r);
        if (song) { sleeve.Source = null; Look.Show(box, false); Motion.Spin(disc, false); if (!await Sound.Play(r.Hear!)) { if (me == turn && !asleep) Skip(); return; } if (me != turn) return; disc.UpdateLayout(); Motion.Spin(disc, true); }
        else { var path = await Art.File_(r.Picture, () => me == turn, true); if (me != turn) return; if (path is null) { Skip(); return; } await Clear(me); if (me != turn) return; if (at + 1 < rounds.Count) _ = Art.File_(rounds[at + 1].Picture, null, true); }
        says.Text = Points(); open = true; next = Environment.TickCount64 + Pause; clock.Start(); foreach (var b in answers.Children.OfType<Button>()) b.IsEnabled = true;
    }
#if DEBUG
    internal (Round? Now, bool Open, int Worth, int Sum) Peek => (at >= 0 && at < rounds.Count ? rounds[at] : null, open, worth, got.Sum());
#endif
    int Pause => song ? 4000 : 3200;
    string Points() => worth == 1 ? "Worth 1 point" : $"Worth {worth} points";
    /// Something that could not be shown or heard is not asked. It costs nothing.
    void Skip() { rounds.RemoveAt(at--); if (rounds.Count < 3) { turn++; field.Children.Clear(); message.Text = song ? "The songs could not be played just now. Check your connection and try again." : "The scenes could not be fetched just now. Check your connection and try again."; Pips(0, 0); state.Text = ""; } else _ = Next(); }
    void Score() { state.Text = $"{got.Sum()} {(got.Sum() == 1 ? "point" : "points")}"; Pips(at, rounds.Count, i => i >= got.Count ? null : got[i] > 0 ? Prefs.Lamp : White(0x70)); }
    void Left() { left5.Children.Clear(); for (var i = 0; i < Worth; i++) left5.Children.Add(new Microsoft.UI.Xaml.Shapes.Ellipse { Width = 9, Height = 9, VerticalAlignment = VerticalAlignment.Center, Fill = i < worth ? White(255) : White(0x38) }); }

    /// The picture as it is worth just now: a handful of dots at five points, whole at one.
    async Task Clear(int me, bool whole = false)
    {
        var n = whole ? 0 : new[] { 0, 120, 52, 26, 13, 7 }[worth]; var pic = await Art.Load(rounds[at].Picture, n == 0 ? (int)Math.Max(400, frame.Width) : n); if (me != turn || asleep || pic is null) return; under.Source = over.Source; over.Source = pic; Motion.FadeIn(over, whole ? 420 : 700);
    }
    void Tick()
    {
        if (!open || asleep || Environment.TickCount64 < next) return; if (worth == 1) { if (!song) return; clock.Stop(); return; } worth--; next = Environment.TickCount64 + Pause; Left(); says.Text = Points(); if (!song) _ = Clear(turn);
    }

    void Answers(Round r)
    {
        answers.Children.Clear();
        for (var i = 0; i < r.Answers.Count; i++)
        {
            var n = i; var a = r.Answers[i]; var g = new Grid { ColumnSpacing = 14 }; foreach (var w in new[] { new GridLength(20), new(1, GridUnitType.Star), GridLength.Auto }) g.ColumnDefinitions.Add(new() { Width = w });
            // two may begin the same way, so a long one gets a second line
            var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { new TextBlock { Text = a.Title, FontSize = a.Title.Length > 34 ? 14 : 15.5, LineHeight = a.Title.Length > 34 ? 17 : 0, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis } } }; if (!string.IsNullOrEmpty(a.Sub)) words.Children.Add(new TextBlock { Text = a.Sub, FontSize = 13, Opacity = 0.72, FontWeight = Microsoft.UI.Text.FontWeights.Normal, TextTrimming = TextTrimming.CharacterEllipsis });
            var key = Look.Caps((i + 1).ToString(), 22); key.Opacity = 0.8; key.HorizontalAlignment = HorizontalAlignment.Center; Grid.SetColumn(words, 1); g.Children.Add(key); g.Children.Add(words);
            var b = new Button { Style = Look.Of("Act"), Height = 66, CornerRadius = new(14), Padding = new(16, 0, 18, 0), HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Stretch, Content = g, IsEnabled = false }; AutomationProperties.SetName(b, string.IsNullOrEmpty(a.Sub) ? a.Title : $"{a.Title}, {a.Sub}");
            b.Click += (_, _) => { if (open) Take(n); else if (at >= 0 && got.Count > at) _ = Next(); }; Look.Press(b); Grid.SetColumn(b, i % 2); Grid.SetRow(b, i / 2); answers.Children.Add(b);
        }
        Motion.Cascade(answers.Children, 0, 14, 40);
    }
    async void Take(int n)
    {
        var r = rounds[at]; open = false; clock.Stop(); var me = turn; var right = n == r.Right; got.Add(right ? worth : 0); Score(); var all = answers.Children.OfType<Button>().ToList();
        void Sign(Button b, string glyph) { if (b.Content is Grid g) { var s = new FontIcon { Glyph = glyph, FontSize = 16, VerticalAlignment = VerticalAlignment.Center }; Grid.SetColumn(s, 2); g.Children.Add(s); } }
        for (var i = 0; i < all.Count; i++) if (i == r.Right) { all[i].Background = Prefs.Lamp; all[i].Foreground = new SolidColorBrush(Prefs.Dark); Sign(all[i], "\uE73E"); if (right) Motion.Pop(all[i]); } else { if (i == n) Sign(all[i], "\uE711"); else all[i].Opacity = 0.78; }
        says.Text = right ? $"{r.Tile.Title}. {(worth == 1 ? "1 point" : $"{worth} points")}" : $"It is {r.Tile.Title}"; left5.Children.Clear();
        if (song) { Look.Show(box, true); sleeve.Source = await Art.Load(r.Tile.Cover, (int)box.Width); Motion.Pop(box); } else await Clear(me, true); if (me != turn) return; Shade(await Art.Tint(await Art.File_(song ? r.Tile.Cover : r.Picture)));
        await Task.Delay(song ? 3200 : right ? 1900 : 2600); if (me == turn && !asleep) _ = Next();
    }

    async void End()
    {
        var me = turn; clock.Stop(); Motion.Spin(disc, false); var sum = got.Sum(); Pips(0, 0); state.Text = ""; var a = await Engine.Post("fun", new Ask { Op = "score", Game = song ? "song" : "guess", N = sum }); MainWindow.Now.Changed(this); if (me != turn) return;
        var big = Look.Caps("0", ActualHeight < 780 ? 84 : 128); big.HorizontalAlignment = HorizontalAlignment.Center; big.Text = sum.ToString(); Motion.Count(big, sum); var again = Look.Button("Play again", "Lead", () => _ = Start());
        var tiles = rounds.Select((r, i) => { var t = r.Tile; t.Shape = song ? "square" : "tall"; t.Shown = true; t.Sub = got.ElementAtOrDefault(i) switch { 0 => "Missed", 1 => "1 point", var n => $"{n} points" }; return t; }).ToList();
        var grid = new ItemsRepeater { ItemTemplate = Look.TileT, Layout = new StackLayout { Orientation = Orientation.Horizontal, Spacing = 16 }, ItemsSource = tiles }; grid.ElementPrepared += Look.Ready; grid.ElementClearing += Look.Gone; var strip = Look.Across(grid); grid.Margin = new(56, 6, 56, 0); strip.MaxWidth = ActualWidth; strip.Margin = new(-56, 12, -56, 0);
        Close(big, new TextBlock { Text = $"of {rounds.Count * Worth} points, {got.Count(g => g > 0)} of {rounds.Count} right", FontSize = 17, TextAlignment = TextAlignment.Center, Margin = new(0, 10, 0, 0) }, new TextBlock { Text = a is { Record: true } ? sum > 0 ? "That is your best so far" : "" : a is { Best: > 0 } ? $"Your best is {a.Best}" : "", FontSize = 15, Opacity = 0.8, TextAlignment = TextAlignment.Center, Margin = new(0, -8, 0, 0) }, Buttons(again), strip); again.Focus(FocusState.Programmatic);
    }
    public override bool Key(VirtualKey k)
    {
        var n = k is >= VirtualKey.Number1 and <= VirtualKey.Number4 ? k - VirtualKey.Number1 : k is >= VirtualKey.NumberPad1 and <= VirtualKey.NumberPad4 ? k - VirtualKey.NumberPad1 : -1; if (at < 0 || at >= rounds.Count) return false;
        if (n >= 0) { if (open && n < rounds[at].Answers.Count) Take(n); return true; } if (k is VirtualKey.Enter or VirtualKey.Space && !open && got.Count > at) { _ = Next(); return true; } return false;
    }
    public override void Sleep() { if (asleep) return; asleep = true; clock.Stop(); Sound.Stop(); under.Source = over.Source = sleeve.Source = null; }
    /// Back after a while: a question that was open is asked anew.
    public override void Wake() { if (!asleep) return; asleep = false; if (at < 0 || at >= rounds.Count) return; if (got.Count > at) _ = Next(); else { at--; _ = Next(); } }
}
