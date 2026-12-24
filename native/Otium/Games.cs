using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.System;
using Windows.UI;

namespace Otium;

/// What the games look like around the edges: the name of the game at the left, how far you are at the right, and the colours of the theme.
public abstract partial class GameView : UserControl, IScreen
{
    protected readonly Grid root = new(), floor = new(), room = new() { Margin = new(56, 62, 56, 34) }; protected bool asleep; protected int turn;
    protected readonly TextBlock title = new() { FontFamily = Look.Poster, FontSize = 54 }, state = new() { FontSize = 15, Opacity = 0.86, VerticalAlignment = VerticalAlignment.Center }, message = new() { FontSize = 17, TextWrapping = TextWrapping.Wrap, MaxWidth = 520, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, TextAlignment = TextAlignment.Center };
    protected readonly StackPanel right = new() { Orientation = Orientation.Horizontal, Spacing = 18, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center }, left = new() { Orientation = Orientation.Horizontal, Spacing = 20 };
    protected readonly Grid field = new(); readonly StackPanel pips = new() { Orientation = Orientation.Horizontal, Spacing = 4, VerticalAlignment = VerticalAlignment.Center };
    public Color Ground { get; protected set; } = Prefs.Light ? Prefs.Room : Prefs.Dark;
    public bool Night => true;
    public double Down => 0;
    public event Action? Moved;

    protected GameView(string name)
    {
        RequestedTheme = Prefs.Theme; title.Text = name; root.Background = new SolidColorBrush(Ground); room.RowDefinitions.Add(new() { Height = GridLength.Auto }); room.RowDefinitions.Add(new());
        left.Children.Add(title); right.Children.Add(state); right.Children.Add(pips); var head = new Grid { ColumnSpacing = 24 }; head.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); head.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); Grid.SetColumn(right, 1); head.Children.Add(Look.Across(left)); head.Children.Add(right); Grid.SetRow(field, 1); room.Children.Add(head); room.Children.Add(field); root.Children.Add(floor); root.Children.Add(room); root.Children.Add(message); Content = root;
        // in a narrow window the choices come first: the bars go, the numbers stay
        SizeChanged += (_, e) => { title.FontSize = e.NewSize.Width < 1000 ? 42 : 54; if (slim == (slim = e.NewSize.Width < 1200)) return; Look.Show(pips, !slim); Slimmed(); };
    }
    protected bool slim; protected virtual void Slimmed() { }
    /// Which section it is played with.
    protected void Kinds(List<Choice> all, string now, Action<string> to, string? any = null)
    {
        if (all.Count + (any is null ? 0 : 1) < 2) return; var b = new ComboBox { Height = 36, CornerRadius = new(18), Padding = new(16, 0, 0, 0), FontSize = 13.5, MinWidth = 120, BorderThickness = new(0), VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 8, 0, 0) }; AutomationProperties.SetName(b, "With what");
        if (any is not null) b.Items.Add(new ComboBoxItem { Content = any, Tag = "" }); foreach (var k in all) b.Items.Add(new ComboBoxItem { Content = k.Label, Tag = k.Value }); b.SelectedIndex = Math.Max(0, all.FindIndex(k => k.Value == now) + (any is null ? 0 : 1)); b.SelectionChanged += (_, _) => to((b.SelectedItem as ComboBoxItem)?.Tag as string ?? ""); left.Children.Add(b);
    }
    /// Side by side in the first line: one of a few ways to play it.
    protected void Ways((string Value, string Label)[] all, string now, Action<string> to)
    {
        var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new(0, 8, 0, 0), VerticalAlignment = VerticalAlignment.Center };
        foreach (var (v, l) in all) { var b = new RadioButton { Content = l, Style = Look.Of("Pill"), GroupName = "way" + GetHashCode(), IsChecked = v == now, VerticalAlignment = VerticalAlignment.Center }; b.Click += (_, _) => { if (now == v) return; now = v; to(v); }; p.Children.Add(b); } left.Children.Add(p);
    }
    /// Small bars: how many of these are behind you.
    protected void Pips(int done, int all, Func<int, Brush?>? paint = null)
    {
        pips.Children.Clear(); for (var i = 0; i < all; i++) pips.Children.Add(new Border { Width = all > 10 ? 14 : 22, Height = 4, CornerRadius = new(2), Background = paint?.Invoke(i) ?? (i < done ? Prefs.Brush : Look.Ink(0x2E)) });
    }
    protected void Shade(Color c) { Ground = Prefs.Ground(c); root.Background = new SolidColorBrush(Ground); Moved?.Invoke(); }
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
            if (enter) { Motion.Enter(b, i == 0 ? -60 : 60, 0, 0, 420); Motion.FadeIn(half, 500); } _ = Picture(); async Task Picture() { var p = await Art.Load(t.Cover, (int)w, null, h); if (me != turn || asleep) return; Look.Wear(img, name, p, !square); Motion.FadeIn(img, 180); far.Source = await Art.Load(t.Cover, 12); }
        }
        var or = Look.Caps("or", 30); or.HorizontalAlignment = HorizontalAlignment.Center; or.Opacity = 0.7; or.Margin = new(0, -52, 0, -6); Grid.SetColumnSpan(or, 2); pair.Children.Add(or);
        floor.Children.Add(Dusk(0xB0, 0x58, 0xE0)); await Task.CompletedTask;
    }
    /// The ground of the theme over the picture behind, so the words on it can be read whatever its colours.
    static Microsoft.UI.Xaml.Shapes.Rectangle Dusk(byte top, byte middle, byte end)
    {
        var c = Prefs.Light ? Prefs.Room : Prefs.Dark; if (Prefs.Light) (top, middle, end) = (0xE0, 0xB8, 0xF0); Color A(byte a) => Color.FromArgb(a, c.R, c.G, c.B);
        var r = new Microsoft.UI.Xaml.Shapes.Rectangle { IsHitTestVisible = false, Fill = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(0, 1), GradientStops = { new() { Color = A(top), Offset = 0 }, new() { Color = A(middle), Offset = 0.45 }, new() { Color = A(end), Offset = 1 } } } }; Grid.SetColumnSpan(r, 2); return r;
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
        floor.Children.Clear(); var p = await Art.Load(t.Cover, (int)w, null, h); if (me != turn || asleep) return; Look.Wear(img, name, p, !square); if (enter) Motion.Pop(cover); Shade(await Art.Tint(await Art.File_(t.Cover)));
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

/// Guess it: a scene as a handful of dots. Guess the song: one second of it. Nothing moves on by itself: you ask for more when you want it, and answer whenever you know.
/// Each step costs a point.
public sealed partial class QuizView : GameView
{
    const int Worth = 5; static readonly int[] Secs = [1, 5, 10, 20, 30]; static string whose = "known"; readonly bool song; string kind = ""; List<Round> rounds = []; readonly List<int> got = []; int at = -1, worth = Worth; bool open;
    readonly Grid frame = new() { CornerRadius = new(14), Background = Look.Ink(0x12), VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center }, answers = new() { ColumnSpacing = 12, RowSpacing = 12, HorizontalAlignment = HorizontalAlignment.Center }, line = new() { HorizontalAlignment = HorizontalAlignment.Center, Height = 70, ColumnSpacing = 20 };
    readonly Image under = Pic(), over = Pic(), sleeve = Pic(); readonly Viewbox small = new() { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }; readonly Grid disc = new() { Width = 306, Height = 306, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }, box = new() { CornerRadius = new(10), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    readonly StackPanel left5 = new() { Orientation = Orientation.Horizontal, Spacing = 5, VerticalAlignment = VerticalAlignment.Center }, acts = new() { Orientation = Orientation.Horizontal, Spacing = 10, VerticalAlignment = VerticalAlignment.Center }; readonly TextBlock says = new() { FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis };
    readonly Grid tape_ = new() { ColumnSpacing = 6, HorizontalAlignment = HorizontalAlignment.Center, Margin = new(0, 0, 0, 2) }; readonly (Border Track, Border Heard, TextBlock Name)[] parts = new (Border, Border, TextBlock)[5];
    readonly Button play, more, tell, go, keep;
    static Image Pic() => new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };

    public QuizView(bool song, List<Choice> kinds) : base(song ? "Guess the song" : "Guess it")
    {
        this.song = song; if (!song) Kinds(kinds, "", v => { kind = v; _ = Start(); }, "Anything"); Ways([("known", song ? "My songs" : "Titles I know"), ("new", "New to me"), ("all", "Both")], whose, v => { whose = v; _ = Start(); });
        play = Look.Button("", "Lead", Hear); more = Look.Button("", "Act", More); tell = Look.Button("Show the answer", "Act", () => Take(-1)); go = Look.Button("Next", "Lead", () => _ = Next()); keep = Look.Button("", "Act", Keep_); go.MinWidth = 120; play.MinWidth = 150; more.MinWidth = 150; foreach (var b in new[] { play, more, tell, keep, go }) acts.Children.Add(b);
        ToolTipService.SetToolTip(song ? play : more, "Space"); ToolTipService.SetToolTip(go, "Space or Enter"); line.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); line.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); line.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        for (var i = 0; i < 5; i++) { var heard = new Border { CornerRadius = new(4), Background = Prefs.Brush, HorizontalAlignment = HorizontalAlignment.Left, Width = 0 }; var track = new Border { Height = 8, CornerRadius = new(4), Child = heard }; var name = new TextBlock { Text = Seconds(Secs[i]), FontSize = 13, HorizontalAlignment = HorizontalAlignment.Right }; parts[i] = (track, heard, name); tape_.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); var part = new StackPanel { Spacing = 6, Children = { track, name } }; Grid.SetColumn(part, i); tape_.Children.Add(part); }
        Grid.SetColumn(says, 1); Grid.SetColumn(acts, 2); line.Children.Add(left5); line.Children.Add(says); line.Children.Add(acts);
        for (var i = 0; i < 2; i++) { answers.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); answers.RowDefinitions.Add(new() { Height = GridLength.Auto }); }
        field.RowDefinitions.Add(new()); for (var i = 0; i < 3; i++) field.RowDefinitions.Add(new() { Height = GridLength.Auto }); clock.Tick += (_, _) => Tick(); SizeChanged += (_, e) => Fit(e.NewSize.Width, e.NewSize.Height); Fit(1400, 860);
        if (song) { Look.Record(disc, 306, Prefs.Lamp.Color, Ground); frame.Background = null; frame.CornerRadius = new(0); box.Children.Add(sleeve); small.Child = disc; frame.Children.Add(small); frame.Children.Add(box); } else { frame.Children.Add(under); frame.Children.Add(over); }
        Unloaded += (_, _) => { LetGo(true); turn++; }; _ = Start();
    }
    void Fit(double w, double h)
    {
        var tall = Math.Clamp(h - 62 - 80 - 234 - 34 - (song ? 34 : 0), 150, 620); var wide = Math.Min(w - 112, tall * 16 / 9); (frame.Width, frame.Height) = song ? (Math.Max(tall, 306), tall) : (wide, wide * 9 / 16); answers.Width = line.Width = Math.Min(w - 112, Math.Max(860, frame.Width)); (box.Width, box.Height) = (Math.Min(tall, 306) * 0.72, Math.Min(tall, 306) * 0.72);
        small.Width = small.Height = Math.Min(tall, 306); tape_.Width = line.Width; Bar();
    }

    async Task Start()
    {
        var me = ++turn; LetGo(true); Sound.Stop(); field.Children.Clear(); got.Clear(); rounds = []; at = -1; open = false; Pips(0, 0); state.Text = ""; message.Text = song ? "Finding ten songs" : "Choosing ten scenes"; Shade(Prefs.Read("#8A8A98"));
        var d = await Engine.Get(song ? "songs?whose=" + whose : $"quiz?kind={kind}&whose={whose}", Wire.Default.QuizData); if (me != turn) return; if (d is not { Rounds.Count: > 0 }) { message.Text = d?.Empty ?? "The app's engine did not answer. Try again."; return; }
        message.Text = ""; rounds = d.Rounds; Grid.SetRow(frame, 0); Grid.SetRow(tape_, 1); Grid.SetRow(line, 2); Grid.SetRow(answers, 3); Look.Show(tape_, song); foreach (var e in new UIElement[] { frame, tape_, line, answers }) { if (VisualTreeHelper.GetParent(e) is Panel p) p.Children.Remove(e); field.Children.Add(e); } _ = Next();
    }
    async Task Next()
    {
        var me = ++turn; LetGo(); Sound.Stop(); if (++at >= rounds.Count) { End(); return; } var r = rounds[at]; open = false; worth = Worth; Score(); if (!song) { over.Source = under.Source = null; frame.Background = Look.Ink(0x12); } Answers(r); Label();
        if (song) { sleeve.Source = null; Look.Show(box, false); Motion.Spin(disc, false); var t = await (soonOf == r.Hear && soon is not null ? soon : Tape(r.Hear!)); (soon, soonOf) = (null, null); if (me != turn || asleep) { t?.Dispose(); return; } if (t is null) { Skip(); return; } tape = t; Bar(); }
        else { var path = await Art.File_(r.Picture, () => me == turn, true); if (me != turn) return; if (path is null) { Skip(); return; } await Clear(me); if (me != turn) return; if (at + 1 < rounds.Count) _ = Art.File_(rounds[at + 1].Picture, null, true); }
        open = true; Label(); foreach (var b in answers.Children.OfType<Button>()) b.IsEnabled = true; Land();
    }
#if DEBUG
    internal (Round? Now, bool Open, int Worth, int Sum, bool Playing, double Heard) Peek => (at >= 0 && at < rounds.Count ? rounds[at] : null, open, worth, got.Sum(), clock.IsEnabled, tape?.PlaybackSession.Position.TotalSeconds ?? 0);
#endif
    bool Answered => got.Count > at;
    static string Seconds(int n) => n == 1 ? "1 second" : $"{n} seconds";
    /// What the line between the question and the answers says, and which buttons stand in it.
    void Label()
    {
        var asking = at >= 0 && !Answered; left5.Children.Clear(); if (asking) for (var i = 0; i < Worth; i++) left5.Children.Add(new Microsoft.UI.Xaml.Shapes.Ellipse { Width = 9, Height = 9, VerticalAlignment = VerticalAlignment.Center, Fill = i < worth ? Prefs.Brush : Look.Ink(0x38) });
        if (asking) says.Text = open ? worth == 1 ? "Worth 1 point" : $"Worth {worth} points" : song ? "Getting the song" : ""; var step = Worth - worth;
        Look.Show(play, song && asking); Look.Show(more, asking && worth > 1); Look.Show(tell, asking); Look.Show(go, !asking); play.IsEnabled = more.IsEnabled = tell.IsEnabled = open; go.Content = at + 1 >= rounds.Count ? "See the result" : "Next";
        play.Content = clock.IsEnabled ? "Stop" : "Play " + Seconds(Secs[step]); more.Content = song ? worth > 1 ? "Give me " + Seconds(Secs[step + 1]) : "" : "Show me more"; Look.Show(keep, !asking && at >= 0 && rounds[at].Tile is { Id: null, Key: not null });
        says.Margin = new(asking ? 0 : -20, 0, 0, 0);       // no dots before it: it begins where the answers begin
        if (!asking && at >= 0) { var t = rounds[at].Tile; var added = t.AddedUid is not null; keep.IsEnabled = !added; keep.Content = (t.Kind, added) switch { ("music", true) => "Saved", ("music", _) => "Save it", ("game", true) => "On your wishlist", ("game", _) => "Add to wishlist", (_, true) => "On your plan", _ => "Add to plan" }; Look.Show(keep, t.Id is null && t.Key is not null || added); }
        Bar();
    }
    /// Something that could not be shown or heard is not asked. It costs nothing.
    void Skip() { rounds.RemoveAt(at--); if (rounds.Count < 3) { turn++; field.Children.Clear(); message.Text = song ? "The songs could not be played just now. Check your connection and try again." : "The scenes could not be fetched just now. Check your connection and try again."; Pips(0, 0); state.Text = ""; } else _ = Next(); }
    protected override void Slimmed() { if (at >= 0 && at < rounds.Count) Score(); }
    void Score() { state.Text = (slim ? $"{at + 1} of {rounds.Count}  ·  " : "") + $"{got.Sum()} {(got.Sum() == 1 ? "point" : "points")}"; Pips(at, rounds.Count, i => i >= got.Count ? null : got[i] > 0 ? Prefs.Brush : Look.Ink(0x70)); }
    /// One step on: a sharper picture, or a longer piece from the beginning.
    void More() { if (!open || worth <= 1) return; worth--; Label(); if (song) { Halt(); Hear(); } else _ = Clear(turn); if (worth == 1 && !song) tell.Focus(FocusState.Programmatic); else if (worth == 1) play.Focus(FocusState.Programmatic); }

    /// The picture as it is worth just now: a handful of dots at five points, clear at one.
    async Task Clear(int me, bool whole = false)
    {
        var n = whole ? 0 : new[] { 0, 0, 64, 30, 14, 7 }[worth]; var pic = await Art.Load(rounds[at].Picture, n == 0 ? (int)Math.Max(400, frame.Width) : n, null, n == 0 ? frame.Height : 0); if (me != turn || asleep || pic is null) return; under.Source = over.Source; over.Source = pic; Motion.FadeIn(over, whole ? 420 : 500);
    }

    /* ---- the song, as far as you have asked for it */
    Windows.Media.Playback.MediaPlayer? tape; Task<Windows.Media.Playback.MediaPlayer?>? soon; string? soonOf; readonly DispatcherTimer clock = new() { Interval = TimeSpan.FromMilliseconds(30) };
    /// A song that is ready to start at the click. Null when it cannot be had.
    static async Task<Windows.Media.Playback.MediaPlayer?> Tape(string id)
    {
        if ((await Engine.Get("preview?id=" + Uri.EscapeDataString(id), Wire.Default.UrlAnswer))?.Url is not { } url) return null;
        var p = new Windows.Media.Playback.MediaPlayer { AutoPlay = false, Volume = 0.6 }; p.CommandManager.IsEnabled = false; var ready = new TaskCompletionSource<bool>(); p.MediaOpened += (_, _) => ready.TrySetResult(true); p.MediaFailed += (_, _) => ready.TrySetResult(false); p.Source = Windows.Media.Core.MediaSource.CreateFromUri(new Uri(url));
        await Task.WhenAny(ready.Task, Task.Delay(9000)); if (ready.Task is { IsCompleted: true, Result: true }) return p; p.Dispose(); return null;
    }
    void Hear()
    {
        if (tape is not { } t || !open) return; if (clock.IsEnabled) { Halt(); Label(); return; }
        Sound.Stop(); t.PlaybackSession.Position = TimeSpan.Zero; t.Play(); clock.Start(); disc.UpdateLayout(); Motion.Spin(disc, true); Label();
    }
    void Halt() { clock.Stop(); tape?.Pause(); Motion.Spin(disc, false); }
    void Tick()
    {
        if (tape is not { } t) { clock.Stop(); return; } var s = t.PlaybackSession.Position.TotalSeconds; var end = Answered ? 30 : Secs[Worth - worth]; Fill(s);
        if (s >= end || s > 1 && t.PlaybackSession.PlaybackState == Windows.Media.Playback.MediaPlaybackState.Paused) { Halt(); Fill(end); if (!Answered) Label(); }
    }
    /// Five pieces of the bar, each as long as what one step gives you: those you may hear are darker, and the sound runs through them.
    void Bar() { if (!song) return; for (var i = 0; i < 5; i++) { var may = at >= 0 && (Answered || i <= Worth - worth); parts[i].Track.Background = Look.Ink((byte)(may ? 0x60 : 0x24)); parts[i].Name.Opacity = may ? 0.95 : 0.7; } if (!clock.IsEnabled) Fill(0); }
    void Fill(double s) { var one = Math.Max(0, (tape_.Width - 24) / 5); for (var i = 0; i < 5; i++) { double from = i == 0 ? 0 : Secs[i - 1]; parts[i].Heard.Width = one * Math.Clamp((s - from) / (Secs[i] - from), 0, 1); } }
    void LetGo(bool all = false) { clock.Stop(); tape?.Dispose(); tape = null; if (all && soon is { } s) { (soon, soonOf) = (null, null); s.ContinueWith(x => x.Result?.Dispose(), TaskContinuationOptions.OnlyOnRanToCompletion); } }

    void Answers(Round r)
    {
        answers.Children.Clear();
        for (var i = 0; i < r.Answers.Count; i++)
        {
            var n = i; var a = r.Answers[i]; var g = new Grid { ColumnSpacing = 14 }; foreach (var w in new[] { new GridLength(20), new(1, GridUnitType.Star), GridLength.Auto }) g.ColumnDefinitions.Add(new() { Width = w });
            // two may begin the same way, so a long one gets a second line
            var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { new TextBlock { Text = a.Title, FontSize = a.Title.Length > 34 ? 14 : 15.5, LineHeight = a.Title.Length > 34 ? 17 : 0, TextWrapping = TextWrapping.Wrap, MaxLines = 2, TextTrimming = TextTrimming.CharacterEllipsis } } }; if (!string.IsNullOrEmpty(a.Sub)) words.Children.Add(new TextBlock { Text = a.Sub, FontSize = 13, Opacity = 0.82, FontWeight = Microsoft.UI.Text.FontWeights.Normal, TextTrimming = TextTrimming.CharacterEllipsis });
            var key = Look.Caps((i + 1).ToString(), 22); key.Opacity = 0.8; key.HorizontalAlignment = HorizontalAlignment.Center; Grid.SetColumn(words, 1); g.Children.Add(key); g.Children.Add(words);
            var b = new Button { Style = Look.Of("Act"), Height = 66, CornerRadius = new(14), Padding = new(16, 0, 18, 0), HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Stretch, Content = g, IsEnabled = false }; AutomationProperties.SetName(b, string.IsNullOrEmpty(a.Sub) ? a.Title : $"{a.Title}, {a.Sub}");
            b.Click += (_, _) => { if (open) Take(n); }; Look.Press(b); Grid.SetColumn(b, i % 2); Grid.SetRow(b, i / 2); answers.Children.Add(b);
        }
        Motion.Cascade(answers.Children, 0, 14, 40);
    }
    /// The answer you chose, or none: then it is only shown.
    async void Take(int n)
    {
        if (!open) return; var r = rounds[at]; open = false; var me = turn; var right = n == r.Right; got.Add(right ? worth : 0); Score(); var all = answers.Children.OfType<Button>().ToList();
        void Sign(Button b, string glyph) { if (b.Content is Grid g) { var s = new FontIcon { Glyph = glyph, FontSize = 16, VerticalAlignment = VerticalAlignment.Center }; Grid.SetColumn(s, 2); g.Children.Add(s); } }
        for (var i = 0; i < all.Count; i++) if (i == r.Right) { all[i].Background = Prefs.Lamp; all[i].Foreground = new SolidColorBrush(Prefs.Dark); Sign(all[i], "\uE73E"); if (right) Motion.Pop(all[i]); } else { if (i == n) Sign(all[i], "\uE711"); else all[i].Opacity = 0.84; }
        says.Text = right ? $"{r.Tile.Title}. {(worth == 1 ? "1 point" : $"{worth} points")}" : $"It is {r.Tile.Title}"; Label(); go.Focus(FocusState.Programmatic);
        if (song) { if (tape is { } t && !clock.IsEnabled) { t.Play(); clock.Start(); disc.UpdateLayout(); Motion.Spin(disc, true); } if (at + 1 < rounds.Count && soon is null) { soonOf = rounds[at + 1].Hear; soon = Tape(soonOf!); } Look.Show(box, true); sleeve.Source = await Art.Load(r.Tile.Cover, (int)box.Width, null, box.Height); Motion.Pop(box); } else await Clear(me, true);
        if (me != turn) return; Shade(await Art.Tint(await Art.File_(song ? r.Tile.Cover : r.Picture)));
    }
    /// Something you did not know, and would like to.
    async void Keep_()
    {
        if (at < 0 || rounds[at].Tile is not { Id: null, Key: not null, AddedUid: null } t) return; t.AddedUid = ""; Label();
        if (await Engine.Post("do", new Ask { Op = "add", Key = t.Key }) is { Ok: true } a) { (t.AddedUid, t.Id) = (a.Uid ?? "", a.Id); MainWindow.Now.Added(a, t.Title, t.Kind, null, t.Key, () => { (t.AddedUid, t.Id) = (null, null); Label(); }, this); }
        else { t.AddedUid = null; MainWindow.Now.Say("That did not work. Try again."); } Label();
    }

    async void End()
    {
        var me = turn; LetGo(true); Motion.Spin(disc, false); var sum = got.Sum(); Pips(0, 0); state.Text = ""; var a = await Engine.Post("fun", new Ask { Op = "score", Game = song ? "song" : "guess", N = sum }); MainWindow.Now.Changed(this); if (me != turn) return;
        var big = Look.Caps("0", ActualHeight < 780 ? 84 : 128); big.HorizontalAlignment = HorizontalAlignment.Center; big.Text = sum.ToString(); Motion.Count(big, sum); var again = Look.Button("Play again", "Lead", () => _ = Start());
        var tiles = rounds.Select((r, i) => { var t = r.Tile; t.Shape = song ? "square" : "tall"; t.Shown = true; t.Sub = got.ElementAtOrDefault(i) switch { 0 => "Missed", 1 => "1 point", var n => $"{n} points" }; return t; }).ToList();
        var grid = new ItemsRepeater { ItemTemplate = Look.TileT, Layout = new StackLayout { Orientation = Orientation.Horizontal, Spacing = 16 }, ItemsSource = tiles }; grid.ElementPrepared += Look.Ready; grid.ElementClearing += Look.Gone; var strip = Look.Across(grid); grid.Margin = new(56, 6, 56, 0); strip.MaxWidth = ActualWidth; strip.Margin = new(-56, 12, -56, 0);
        Close(big, new TextBlock { Text = $"of {rounds.Count * Worth} points, {got.Count(g => g > 0)} of {rounds.Count} right", FontSize = 17, TextAlignment = TextAlignment.Center, Margin = new(0, 10, 0, 0) }, new TextBlock { Text = a is { Record: true } ? sum > 0 ? "That is your best so far" : "" : a is { Best: > 0 } ? $"Your best is {a.Best}" : "", FontSize = 15, Opacity = 0.8, TextAlignment = TextAlignment.Center, Margin = new(0, -8, 0, 0) }, Buttons(again), strip); again.Focus(FocusState.Programmatic);
    }
    /// 1 to 4 answer. Space does what the next step is: play it, show more, go on.
    public override bool Key(VirtualKey k)
    {
        var n = k is >= VirtualKey.Number1 and <= VirtualKey.Number4 ? k - VirtualKey.Number1 : k is >= VirtualKey.NumberPad1 and <= VirtualKey.NumberPad4 ? k - VirtualKey.NumberPad1 : -1; if (at < 0 || at >= rounds.Count) return false;
        if (n >= 0) { if (open && n < rounds[at].Answers.Count) Take(n); return true; } if (Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(XamlRoot) is ComboBox or RadioButton) return false;
        if (Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(XamlRoot) is Button) return false;       // a button presses itself
        if (Answered && k is VirtualKey.Enter or VirtualKey.Space && Answered) { _ = Next(); return true; } if (k == VirtualKey.Space) { if (song) Hear(); else More(); return true; } return false;
    }
    public override void Land() { if (open) (song ? play : more).Focus(FocusState.Programmatic); }
    public override void Sleep() { if (asleep) return; asleep = true; LetGo(true); under.Source = over.Source = sleeve.Source = null; }
    /// Back after a while: a question that was open is asked anew, and one that was answered shows its answer still.
    public override void Wake() { if (!asleep) return; asleep = false; if (at < 0 || at >= rounds.Count) return; if (!Answered) { at--; _ = Next(); } else if (song) _ = Again(); else _ = Clear(turn, true); async Task Again() => sleeve.Source = await Art.Load(rounds[at].Tile.Cover, (int)box.Width, null, box.Height); }
}
