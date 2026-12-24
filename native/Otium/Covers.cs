using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// Putting a cover or a big picture of your choice on a title.
public static class Wardrobe
{
    /// An empty value is the usual one again. `now` hears what it wears from then on, also when it is taken back.
    public static async Task<bool> Put(Tile of, bool back, string value, Action<string>? now = null, bool undone = false)
    {
        if (await Engine.Post("cover", new Ask { Op = back ? "back" : "poster", Id = of.Id, Key = of.Key, Value = value }) is not { Ok: true } a) { MainWindow.Now.Say("That did not work. Try again."); return false; }
        now?.Invoke(value); MainWindow.Now.Changed(); if (undone) return true; var was = a.Url ?? "";
        MainWindow.Now.Say(value == "" ? "The usual one is back" : back ? $"{of.Title} has a new big picture" : $"{of.Title} has a new cover", async () => await Put(of, back, was, now, true)); return true;
    }
    static Frame Form(Tile of, bool back, Action<string>? now)
    {
        var square = of.Kind == "music"; return new(back ? "The big picture" : "The cover", back ? "Use this picture" : "Use this cover", back ? 16 / 9.0 : square ? 1 : 2 / 3.0, back ? 1920 : square ? 1000 : 780, false,
            async all => await Put(of, back, await Frame.Store(all, "covers", back ? "back" : "cover"), now) ? null : "the engine did not answer");
    }
    public static void FromPc(Tile of, bool back, Action<string>? now = null) => Portrait.FromPc(path => Crop.Open(path, Form(of, back, now)));
    /// One of its pictures: worn as it is when it has the right shape, cut first when it has not.
    public static async Task From(Tile of, Tile pic, bool back, Action<string>? now = null)
    {
        var fits = pic.Shape == (back ? "shot" : of.Kind == "music" ? "plate" : "sheet"); if (fits && pic.Url is { } url) { MainWindow.Now.Shut(); await Put(of, back, url, now); return; }
        MainWindow.Now.Say("Getting the full picture"); string? path = null; foreach (var u in new[] { pic.Full, pic.Url, pic.Poster }) if (u is not null && (path = await Art.File_(u, first: true)) is not null) break;
        MainWindow.Now.Hush(); await Crop.Open(path, Form(of, back, now));
    }
}

/// Everything one title could wear: the covers and big pictures its sites have, by source, and pictures from this PC. A click puts one on.
public sealed partial class CoverView : UserControl, IScreen
{
    readonly Tile of; readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly TextBlock title = new() { Text = "Choose a cover", FontFamily = Look.Poster, FontSize = 54, Margin = new(56, 62, 0, 0) }, name = new() { FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap, MaxLines = 3, TextTrimming = TextTrimming.CharacterEllipsis },
        state = new() { Style = Look.Of("Soft"), FontSize = 13.5 }, message = new() { FontSize = 16, Opacity = 0.78, TextWrapping = TextWrapping.Wrap };
    readonly StackPanel side = new() { Spacing = 4, Width = 216, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new(56, 150, 0, 0) }, page = new() { Spacing = 30 }, tools = new() { Orientation = Orientation.Horizontal, Spacing = 8 };
    readonly Image now = new() { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }; readonly Grid frame;
    readonly Waiting wait; readonly Button usual; CoverData? data; bool back, asleep; double wasAt; int turn; string worn = ""; readonly List<(ItemsRepeater Grid, List<Tile> Tiles)> groups = [];
    public Color Ground => Prefs.Room;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;
    bool Square => of.Kind == "music";

    public CoverView(Tile t)
    {
        of = new Tile { Id = t.Id, Key = t.Key, Kind = t.Kind, Title = t.Title, Poster = t.Poster, Wide = t.Wide, Back = t.Back }; name.Text = t.Title;
        frame = new() { CornerRadius = new(10), Background = Look.Ink(0x16), Margin = new(0, 0, 0, 10), Children = { now } }; side.Children.Add(frame); side.Children.Add(name); side.Children.Add(state);
        var pick = "wear" + GetHashCode(); foreach (var (b, l) in new[] { (false, "Cover"), (true, "Big picture") }) { if (b && Square) continue; var p = new RadioButton { Content = l, Style = Look.Of("Pill"), GroupName = pick, IsChecked = !b }; p.Click += (_, _) => { if (back != b) { back = b; Draw(); } }; tools.Children.Add(p); }
        if (Square) tools.Children.Clear(); else tools.Children.Add(new Border { Width = 14 });
        tools.Children.Add(Look.Button("From this PC", "Small", () => Wardrobe.FromPc(of, back, Put(back)))); tools.Children.Add(usual = Look.Button("Back to the usual one", "Small", () => _ = Wardrobe.Put(of, back, "", Put(back))));
        scroll.Content = page; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll, side, title } }; title.VerticalAlignment = VerticalAlignment.Top; title.HorizontalAlignment = HorizontalAlignment.Left;
        scroll.ViewChanged += (_, _) => { title.Translation = new(0, (float)-scroll.VerticalOffset, 0); Moved?.Invoke(); }; SizeChanged += (_, e) => Fit(e.NewSize.Width); Fit(1400);
        message.Text = "Asking every site that knows it"; page.Children.Add(tools); page.Children.Add(message); page.Children.Add(wait = Waiting.Grid(Square ? "plate" : "sheet", 16)); wait.Slow += () => { if (data is null) message.Text = "Asking every site that knows it. One of them is slow just now"; }; wait.Show(); Look.Show(usual, false); _ = Show(of.Poster); _ = Load();
    }
    void Fit(double w) { var narrow = w < 1060; Look.Show(side, !narrow); page.Margin = new(narrow ? 56 : 320, 150, 56, 60); }

    async Task Load()
    {
        var ask = (of.Id is null ? "" : "id=" + Uri.EscapeDataString(of.Id) + "&") + (of.Key is null ? "" : "key=" + Uri.EscapeDataString(of.Key)); var d = await Engine.Get("covers?" + ask, Wire.Default.CoverData);
        wait.Done(); if (d is not { Error: null }) { message.Text = d?.Error ?? "The covers could not be read just now. Check your connection and try again."; return; }
        (data, of.Id, of.Key) = (d, d.Id ?? of.Id, d.Key ?? of.Key); name.Text = d.Title; Draw();
    }
    string Usual => (back ? data?.UsualBack : data?.UsualPoster) ?? "";
    /// The rows of the part that is open.
    void Draw()
    {
        if (data is not { } d) return; worn = (back ? d.Back : d.Poster) ?? ""; groups.Clear(); while (page.Children.Count > 1) page.Children.RemoveAt(1);
        var shape = back ? "shot" : Square ? "plate" : "sheet"; if (scroll.VerticalOffset > 1) scroll.ChangeView(null, 0, null, true);
        void Group(string head, string hint, string form, IEnumerable<Tile> tiles, Action<Tile> act)
        {
            var all = tiles.ToList(); if (all.Count == 0) return; for (var i = 0; i < all.Count; i++) { all[i].Shape = form; all[i].Do = act; if (all[i].Title == "") all[i].Title = all.Count > 1 ? $"{head}, {i + 1} of {all.Count}" : head; }
            var top = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12, Children = { new TextBlock { Text = head, Style = Look.Of("Head") } } }; if (hint != "") top.Children.Add(new TextBlock { Text = hint, FontSize = 13, Opacity = 0.66, VerticalAlignment = VerticalAlignment.Bottom, Margin = new(0, 0, 0, 2) });
            var grid = new ItemsRepeater { ItemTemplate = Look.TileT, VerticalCacheLength = 0.5, Layout = new UniformGridLayout { MinItemWidth = Tile.Broad(form), MinItemHeight = Tile.Tall(form), MinColumnSpacing = 16, MinRowSpacing = 16 } };
            grid.ElementPrepared += Look.Ready; grid.ElementClearing += Look.Gone; if (!asleep) grid.ItemsSource = all; groups.Add((grid, all)); page.Children.Add(new StackPanel { Spacing = 12, Children = { top, grid } });
        }
        var first = new List<Tile>(); if (worn.StartsWith("otium:")) first.Add(new Tile { Title = "From this PC", Poster = worn, Url = worn }); if (Usual != "") first.Add(new Tile { Title = "The usual one", Poster = Usual, Url = "" });
        var rows = (back ? d.Backs : d.Covers).Select(r => (r.Title, r.Hint, Tiles: r.Tiles.Where(t => !Art.Same(t.Url, Usual)).Select(t => new Tile { Title = t.Title, Poster = t.Poster, Url = t.Url }).ToList())).Where(r => r.Tiles.Count > 0).ToList();
        var few = rows.Where(r => r.Tiles.Count < 5).ToList(); rows.RemoveAll(few.Contains); foreach (var r in few) foreach (var t in r.Tiles) { if (t.Title == "" || t.Title.Equals(d.Title, StringComparison.CurrentCultureIgnoreCase)) t.Title = r.Hint == "" ? r.Title : $"{r.Title}, {r.Hint}"; first.Add(t); }      // a site with little to show gets no row of its own
        if (few.Count == 0 && rows.Count > 0) { rows[0].Tiles.InsertRange(0, first); first.Clear(); }
        Action<Tile> wear = t => _ = Wardrobe.Put(of, back, t.Url ?? "", Put(back)); Group(few.Count == 0 ? "The usual one" : back ? "Big pictures" : "Covers", "", shape, first, wear); foreach (var r in rows) Group(r.Title, r.Hint, shape, r.Tiles, wear);
        if (!back) Group("Cut one from a scene", "drag the part you like into the frame", "shot", d.Backs.SelectMany(r => r.Tiles).Take(12).Select(t => new Tile { Title = "", Poster = t.Poster, Url = t.Url }), t => _ = Wardrobe.From(of, t, false, Put(false)));
        message.Text = d.Hint ?? (few.Count + rows.Count > 0 ? "" : back ? "No site has a big picture of this one. You can use one from this PC." : "No other cover was found. You can use a picture from this PC."); if (message.Text != "") page.Children.Add(message);
        Mark(); if (IsLoaded) Motion.Enter(page, 0, 14, 0, 300);
    }
    /// It wears this from now on: the tick goes there, and so does the large one at the side.
    Action<string> Put(bool scene) => value =>
    {
        if (value.StartsWith("cover-") || value.StartsWith("back-")) value = "otium:" + value; var own = value.StartsWith("otium:") || worn.StartsWith("otium:");
        if (data is not { } d) { if (!scene) { of.Poster = value; _ = Show(value); } return; }          // still asking the sites
        if (scene) d.Back = value; else d.Poster = value; if (scene != back) return; worn = value; if (own) Draw(); else Mark();
    };
    void Mark()
    {
        var wears = worn == "" ? Usual : worn; foreach (var (_, tiles) in groups) foreach (var t in tiles) t.Own(t.Shape != "shot" || back ? Art.Same(t.Url == "" ? Usual : t.Url, wears) : false);
        Look.Show(usual, worn != "" && !Art.Same(worn, Usual)); state.Text = worn == "" || Art.Same(worn, Usual) ? "The usual one" : worn.StartsWith("otium:") ? "Yours, from this PC" : "The one you chose"; _ = Show(wears);
    }
    async Task Show(string? url)
    {
        var me = ++turn; frame.Width = 216; frame.Height = back ? 122 : Square ? 216 : 324; var pic = await Art.Load(string.IsNullOrEmpty(url) ? null : url, 216, null, frame.Height); if (me != turn || asleep) return; now.Source = pic; Motion.FadeIn(now, 220);
    }
    public Task Fresh() => Task.CompletedTask;
    public void Land() { if (tools.Children.OfType<Control>().FirstOrDefault() is { } c) c.Focus(FocusState.Programmatic); }
    public void Sleep() { asleep = true; wasAt = scroll.VerticalOffset; now.Source = null; foreach (var (g, _) in groups) g.ItemsSource = null; }
    public void Wake() { if (!asleep) return; asleep = false; foreach (var (g, t) in groups) g.ItemsSource = t; UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); if (data is null) _ = Show(of.Poster); else Mark(); }
}
