#if DEBUG
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation.Peers;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Media;

namespace Otium;

/// Test builds only, two more parts of the tour. "acts" changes titles the way people do and compares every screen with the same screen opened anew:
/// whatever differs was not brought up to date. "scroll" turns the wheel down to the end of every page and writes down what moves that should not.
public sealed partial class MainWindow
{
    sealed record Sight(HashSet<string> There, Dictionary<string, string> Looks, List<string> Words);

    /// Everything a screen says about your titles: which ones it lists, how each looks, and the words around them.
    Sight See()
    {
        var there = new HashSet<string>(); var looks = new Dictionary<string, string>(); var words = new List<string>();
        foreach (var row in Under<ItemsRepeater>(view!).Select(r => r.ItemsSource).OfType<IEnumerable<Row>>().SelectMany(r => r)) if (row.Shape is not ("video" or "shot" or "sheet" or "badge")) foreach (var t in row.Live) there.Add($"{row.Title} / {t.Title}" + (t.Mine && t.AddedUid is not null ? " +" : ""));      // also the rows further down, which are not drawn yet
        foreach (var r in Under<ItemsRepeater>(view!))
        {
            if (r.ItemsSource is not IEnumerable<Tile> all) continue;
            var list = all.ToList(); if (list.Count == 0 || list[0].Shape is "thumb" or "episode" or "video" or "shot" or "sheet" or "badge") continue;
            var head = Motion.Up<ScrollViewer>(r) is { } s && VisualTreeHelper.GetParent(s) is StackPanel { Children: [Grid { Children: [TextBlock h, ..] }, ..] } ? h.Text : "";
            foreach (var t in list) there.Add($"{head} / {t.Title}" + (t.Mine && t.AddedUid is not null ? " +" : ""));
            foreach (var b in Under<Button>(r).Where(b => b.DataContext is Tile))
            {
                var t = (Tile)b.DataContext; var text = Under<TextBlock>(b).Where(x => x.FontSize is 13.5 or 12.5).Select(x => x.Text).ToList(); if (text.Count < 2) continue;
                var tick = Under<Border>(b).Any(x => x.Width == 24 && x.Visibility == Visibility.Visible); var bar = Under<Grid>(b).FirstOrDefault(g => g.Height == 4) is { Visibility: Visibility.Visible } g ? Math.Round(((FrameworkElement)g.Children[0]).Width) : 0;
                looks[$"{head} / {t.Title}"] = $"\"{text[1]}\"{(tick ? ", ticked" : "")}{(bar > 0 ? $", bar {bar}" : "")}";
            }
        }
        foreach (var t in Under<TextBlock>(view!)) if (t.Visibility == Visibility.Visible && t.ActualWidth > 0 && Up<ItemsRepeater>(t) is null && t.Text.Trim().Length > 1 && t.Text[0] < '\uE000') words.Add(t.Text);
        foreach (var p in Under<RadioButton>(view!)) if (p.IsChecked == true) words.Add("chosen: " + (p.Content as string));
        return new(there, looks, words);
    }
    /// The screen in front against the same screen opened anew.
    async Task Same(string what, Func<UserControl> anew, int wait = 2500, bool words = false)
    {
        await Task.Delay(wait); var a = See(); Push(anew()); await Task.Delay(3500); var b = See(); Back(); await Task.Delay(700); var n = 0;
        foreach (var x in a.There.Where(x => !x.EndsWith(" +") && !b.There.Contains(x) && !b.There.Contains(x + " +"))) if (n++ < 4) Note("out of date", what + x, $"{what}: still lists {x}");
        n = 0; foreach (var x in b.There.Where(x => !a.There.Contains(x) && !a.There.Contains(x + " +"))) if (n++ < 4) Note("out of date", what + x, $"{what}: does not list {x}");
        n = 0; foreach (var (k, v) in a.Looks) if (b.Looks.TryGetValue(k, out var w) && w != v && !a.There.Contains(k + " +") && n++ < 4) Note("out of date", what + k, $"{what}: {k} shows {v}, should show {w}");
        if (words) { n = 0; foreach (var x in b.Words.Except(a.Words)) if (n++ < 6) Note("out of date", what + "w" + x, $"{what}: does not say \"{(x.Length > 60 ? x[..60] : x)}\""); }
        did.Add(what);
    }
    readonly List<string> did = [];
    async Task<int> Until(Func<bool> yes, int most) { var c = Stopwatch.StartNew(); while (c.ElapsedMilliseconds < most) { if (yes()) return (int)c.ElapsedMilliseconds; await Task.Delay(15); } return -1; }
    bool Says(string text) => Under<TextBlock>(view!).Any(t => t.Visibility == Visibility.Visible && t.Text.Contains(text));
    ButtonBase? Knob(string text) => Under<ButtonBase>(view!).FirstOrDefault(b => b.Visibility == Visibility.Visible && !ReferenceEquals(b.Style, Look.Of("TileButton")) && (b.Content as string == text || Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(b) == text));
    static void Hit(ButtonBase b) { if (b is RadioButton r) { r.IsChecked = true; Press_(r); } else if (FrameworkElementAutomationPeer.CreatePeerForElement(b) is ButtonAutomationPeer p) p.Invoke(); }
    static void Press_(RadioButton r) { if (FrameworkElementAutomationPeer.CreatePeerForElement(r) is RadioButtonAutomationPeer p) p.Select(); }
    async Task<bool> Tap(string text, string where) { if (await Until(() => Knob(text) is { IsEnabled: true }, 5000) < 0) { Note("broke", where + text, $"{where}: no button \"{text}\""); return false; } Hit(Knob(text)!); return true; }
    /// Chooses a line of the menu of a cover.
    bool Pick_(Tile t, string line, string? under = null)
    {
        var m = Look.Menu(t); var all = m.Items.AsEnumerable(); if (under is not null) all = m.Items.OfType<MenuFlyoutSubItem>().First(i => i.Text == under).Items;
        if (all.OfType<MenuFlyoutItem>().FirstOrDefault(i => i.Text == line) is not { } it) return false;
        ((MenuFlyoutItemAutomationPeer)FrameworkElementAutomationPeer.CreatePeerForElement(it)).Invoke(); return true;
    }
    /// A title on the screen in front, from a row whose picture is really drawn.
    Tile? Shown_(Func<Tile, bool> which) => Under<ItemsRepeater>(view!).Where(r => r.ItemsSource is IEnumerable<Tile>).SelectMany(r => Under<Button>(r)).Select(b => b.DataContext as Tile).FirstOrDefault(t => t is { IsTitle: true, Shape: not "thumb" } && which(t));

    async Task Acts(string[] which)
    {
        bool On(string s) => which.Length == 0 || which.Contains(s);
        async Task Clean() { foreach (var p in VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot)) p.IsOpen = false; Shut(); while (past.Count > 0) { Back(); await Task.Delay(250); } await Task.Delay(400); }
        async Task Sect(string s) { await Clean(); Go(s); await Until(() => Shown_(_ => true) is not null, 15000); await Task.Delay(1500); }
        async Task Lst(string q) { await Clean(); List(q); await Until(() => Shown_(_ => true) is not null, 15000); await Task.Delay(800); }
        async Task Do_(string name, Func<Task> go) { try { await go(); } catch (Exception e) { Note("broke", name, name + ": " + e.GetType().Name + " " + e.Message + " " + e.StackTrace?.Split('\n').FirstOrDefault(l => l.Contains("Otium."))?.Trim()); } }

        void Gone(Tile t, string what, string row = "") { foreach (var x in See().There.Where(x => x.EndsWith("/ " + t.Title) && x.StartsWith(row))) Note("still there", what, $"{what}: {x}"); }
        if (On("loading")) foreach (var k in new[] { "anime", "game" }) await Do_("rate " + k, async () =>
        {
            await Lst($"kind={k}&src=find"); var name = $"rate {k} while its details are still coming"; if (Shown_(t => t.Id is null) is not { } t) { Note("broke", name, name + ": nothing to open"); return; }
            Page(t); if (!await Tap("Rate it 10 of 10", name)) return;
            if (!Says("Getting the details")) Note("broke", name + "2", name + ": the details were there already, so this proves nothing");
            var ms = await Until(() => Says("You gave it 10") && Toast.Visibility == Visibility.Visible | true && Under<TextBlock>(view!).Any(x => x.Text == "You gave it 10"), 12000);
            if (ms < 0 || ms > 150) Note("slow", name, $"{name}: the page shows it {(ms < 0 ? "not within 12 s" : $"after {ms} ms")}");
            for (var i = 0; i < 80; i++) { await Task.Delay(120); if (Under<TextBlock>(view!).Any(x => x.Text == "Not rated yet")) { Note("lost", name, $"{name}: \"Not rated yet\" comes back after {i * 120} ms"); break; } }
            if (Knob("Add to plan") is not null || Knob("Add to wishlist") is not null) Note("out of date", name + "3", name + ": still offers to add it");
            await Same(name, () => new TitleView(t), 200, true);
        });
        if (On("loading")) await Do_("two clicks", async () =>
        {
            await Lst("kind=manga&src=find"); const string name = "two quick clicks"; if (Shown_(t => t.Id is null) is not { } t) return; Page(t);
            if (!await Tap("Rate it 7 of 10", name)) return; await Task.Delay(40); if (!await Tap("On hold", name)) return; await Task.Delay(5000);
            var d = await Engine.Get("page?key=" + Uri.EscapeDataString(t.Key!), Wire.Default.TitleData); if (d is not { MyRating: 7, Status: "paused" }) Note("lost", name, $"{name}: asked for 7 and on hold, kept is {d?.MyRating} and {d?.Status}"); did.Add(name);
        });
        if (On("back")) await Do_("back", async () =>
        {
            await Sect("anime"); if (Shown_(t => t.Id is null && t.Key is not null) is { } a) { Page(a); if (await Tap("Add to plan", "add, then back to the section")) { await Task.Delay(1200); Back(); if (await Until(() => Under<Button>(view!).Any(b => b.DataContext == a && Under<Border>(b).Any(x => x.Width == 24 && x.Visibility == Visibility.Visible)), 4000) is var ms && (ms < 0 || ms > 600)) Note("slow", "tick", $"add, then back to the section: the cover gets its tick {(ms < 0 ? "never" : $"after {ms} ms")}"); await Same("add, then back to the section", () => new SectionView("anime")); } }
            await Lst("kind=game&src=find"); if (Shown_(t => t.Id is null) is { } b) { Page(b); if (await Tap("Rate it 9 of 10", "rate, then back to a list")) { await Task.Delay(1500); Back(); await Same("rate, then back to a list", () => new ListView_("kind=game&src=find")); } }
            await Lst("kind=movie&src=mine&status=planned"); if (Shown_(_ => true) is { } c) { Page(c); if (await Tap("Watched", "watched, then back to the list of plans")) { await Task.Delay(1500); Back(); await Same("watched, then back to the list of plans", () => new ListView_("kind=movie&src=mine&status=planned")); } }
        });
        if (On("not")) await Do_("not for me", async () =>
        {
            await Sect("game"); if (Shown_(t => t.Id is null && t.Key is not null) is { } a) { Page(a); if (await Tap("Not for me", "not for me on its page")) { await Same("not for me on its page", () => new SectionView("game")); Gone(a, "not for me on its page"); } OnToast(this, new()); await Same("not for me taken back", () => new SectionView("game")); }
            foreach (var row in new[] { "New on Steam", "Picked for you" })
            {
                var name = $"not for me in the menu, {row}"; if (Under<ItemsRepeater>(view!).Select(r => r.ItemsSource).OfType<IEnumerable<Row>>().SelectMany(r => r).FirstOrDefault(r => r.Title == row)?.Live.FirstOrDefault(t => t.Id is null && t.Key is not null) is not { } b) { Note("broke", name, name + ": nothing to turn down"); continue; }
                if (Pick_(b, "Not for me")) { await Same(name, () => new SectionView("game")); Gone(b, name); } OnToast(this, new()); await Same(name + ", taken back", () => new SectionView("game"));
            }
        });
        if (On("menu")) await Do_("menu", async () =>
        {
            await Sect("movie"); Tile? a = null; foreach (var t in Under<Button>(view!).Select(b => b.DataContext as Tile).OfType<Tile>().Where(t => t is { IsTitle: true, Id: not null, Shape: not "thumb" }).ToList()) if (await Engine.Get("page?id=" + Uri.EscapeDataString(t.Id!), Wire.Default.TitleData) is { Status: "planned" }) { a = t; break; }
            if (a is null) Note("broke", "menu", "no planned film on the shelf"); else { if (Pick_(a, "Watched")) await Same("watched in the menu", () => new SectionView("movie")); Gone(a, "watched in the menu", "On your plan"); }
            if (Shown_(t => t.Id is null && t.Key is not null) is { } b) { if (Pick_(b, "Add to plan")) await Same("added in the menu", () => new SectionView("movie")); OnToast(this, new()); await Same("added in the menu, taken back", () => new SectionView("movie")); }
            await Lst("kind=tv&src=mine"); if (Shown_(_ => true) is { } c) { if (Pick_(c, "4", "Rate it")) await Same("rated in the menu of a list", () => new ListView_("kind=tv&src=mine")); }
        });
        if (On("deep")) await Do_("deep", async () =>
        {
            await Clean(); Go("home"); await Task.Delay(2500); Push(new ProfileView()); await Task.Delay(2500);
            if (Shown_(t => t.Id is not null && t.Kind is not "music") is { } a) { Page(a); if (await Tap("Rate it 2 of 10", "rate, then back to the profile")) { await Task.Delay(1500); Back(); await Same("rate, then back to the profile", () => new ProfileView(), 2500, true); } }
            Accounts(); await Task.Delay(1500); await Engine.Post("profile", new Ask { Name = "Zoe" }); if (Under<TextBox>(view!).FirstOrDefault(x => x.PlaceholderText == "Your name") is { } n) { n.Text = "Mira"; n.Focus(FocusState.Programmatic); await Task.Delay(200); SearchButton.Focus(FocusState.Programmatic); await Task.Delay(1200); } Back(); await Same("a new name, then back to the profile", () => new ProfileView(), 2500, true);
            await Lst("kind=anime&src=mine"); if (Shown_(_ => true) is { } b) { Page(b); await Task.Delay(1500); if (await Tap(Knob("Remove from my library") is null ? "Hide it here" : "Remove from my library", "taken out, then back to a list")) { await Same("taken out, then back to a list", () => new ListView_("kind=anime&src=mine")); OnToast(this, new()); await Same("taken out, taken back", () => new ListView_("kind=anime&src=mine")); } }
        });
        if (On("pages")) await Do_("pages", async () =>
        {
            await Lst("kind=anime&src=mine"); foreach (var a in Under<Button>(view!).Select(b => b.DataContext as Tile).OfType<Tile>().Where(t => t.IsTitle).Take(6).ToList())
            {
                Page(a); await Task.Delay(9000); if (view is not TitleView) break;
                if (Under<ItemsRepeater>(view!).Where(r => r.ItemsSource is IEnumerable<Row>).SelectMany(r => (IEnumerable<Row>)r.ItemsSource).SelectMany(r => r.Tiles).FirstOrDefault(t => t.IsTitle && !t.Mine && t.Id is null && t.Sub != "This one") is not { } b) { Back(); await Task.Delay(700); continue; }
                Page(b); if (await Tap("Add to plan", "add a related title, then back")) { await Task.Delay(1500); Back(); await Same("add a related title, then back", () => new TitleView(a), 2500); } break;
            }
            await Clean(); Go("home"); await Task.Delay(1500); Push(new SearchView("")); await Until(() => Shown_(_ => true) is not null, 8000); await Task.Delay(1000);
            if (Shown_(t => t.Id is null && !t.Mine) is { } c) { Page(c); if (await Tap(c.Kind == "game" ? "Add to wishlist" : "Add to plan", "add from the search, then back")) { await Task.Delay(1500); Back(); await Same("add from the search, then back", () => new SearchView("")); } }
        });
        await File.WriteAllLinesAsync(Path.Combine(folder, "did.txt"), did);
    }

    /* ------------------------------------------------ the wheel, down to the end */
    async Task Shake(string name)
    {
        var s = Under<ScrollViewer>(view).FirstOrDefault(v => v.ScrollableHeight > 20 && v.ActualHeight > 300 && v.HorizontalScrollMode == ScrollMode.Disabled); if (s is null) { Note("broke", name, name + ": nothing to scroll"); return; }
        s.ChangeView(null, 0, null, true); await Task.Delay(700); var h = WinRT.Interop.WindowNative.GetWindowHandle(this); var to = h;
        EnumChildWindows(h, (c, _) => { var b = new StringBuilder(200); GetClassName(c, b, 200); if (!b.ToString().Contains("InputSite")) return true; to = c; return false; }, 0);
        GetWindowRect(h, out var o); int x = (o.Left + o.Right) / 2, y = o.Top + (o.Bottom - o.Top) * 6 / 10; var seen = new List<(long T, double At, double Tall, double Room)>(); var clock = Stopwatch.StartNew();
        void Each(object? a, object b) => seen.Add((clock.ElapsedMilliseconds, s.VerticalOffset, s.ExtentHeight, s.ScrollableHeight));
        void Turn_(int by) => PostMessage(to, 0x20A, (nint)(by * 65536), (nint)(((long)y << 16) | (uint)(x & 0xffff)));
        CompositionTarget.Rendering += Each; var end = 0;
        for (var i = 0; i < 160 && end < 14; i++) { Turn_(-120); await Task.Delay(70); if (s.VerticalOffset >= s.ScrollableHeight - 2) end++; }
        await Task.Delay(900); var down = seen.Count; if (s.VerticalOffset < s.ScrollableHeight - 2) Note("broke", name + "end", $"{name}: did not reach the end, {s.VerticalOffset:0} of {s.ScrollableHeight:0}");
        for (var i = 0; i < 8; i++) { Turn_(120); await Task.Delay(70); } await Task.Delay(700); CompositionTarget.Rendering -= Each;
        int back = 0, tall = 0; double worst = 0; for (var i = 1; i < down; i++) { var d = seen[i].At - seen[i - 1].At; if (d < -0.6) { back++; worst = Math.Min(worst, d); } if (Math.Abs(seen[i].Tall - seen[i - 1].Tall) > 0.6) tall++; }
        var up = 0; for (var i = down + 1; i < seen.Count; i++) if (seen[i].At - seen[i - 1].At > 0.6) up++;
        var (lo, hi) = (seen.Min(v => v.Tall), seen.Max(v => v.Tall));
        await File.WriteAllLinesAsync(Path.Combine(folder, $"scroll {name}.txt"), seen.Select(v => $"{v.T,6} at {v.At:0.0} of {v.Room:0.0}, page {v.Tall:0.0}").Prepend($"{name}: page height changed {tall} times ({lo:0} to {hi:0}), jumped back {back} times (worst {worst:0} px), and on the way up {up}"));
        if (back > 0 || up > 0) Note("shakes", name, $"{name}: jumps back {back} times on the way down, worst {worst:0} px, {up} times on the way up"); if (tall > 0) Note("page height", name, $"{name}: changes {tall} times while scrolling, {lo:0} to {hi:0} px"); looked++;
    }
    async Task Wheels(string[] which)
    {
        bool On(string s) => which.Length == 0 || which.Contains(s);
        if (On("late")) foreach (var k in new[] { "anime", "game" })          // the details arrive while somebody is reading further down
        {
            if ((await Engine.Get($"list?kind={k}&src=find", Wire.Default.ListData))?.Tiles.Skip(3).FirstOrDefault() is not { } t) continue; Page(t); if (await Until(() => Under<TextBlock>(view!).Any(x => x.Text == "About"), 4000) < 0) { Note("broke", k, $"late {k}: no text to read"); continue; }
            var s = Under<ScrollViewer>(view!).First(v => v.ScrollableHeight > 20 && v.HorizontalScrollMode == ScrollMode.Disabled); s.ChangeView(null, 260, null, true); await Task.Delay(500); var head = Under<OwnView>(view!).First(); double At() => head.TransformToVisual(Root).TransformPoint(default).Y; var from = At(); var most = 0.0; var rows = Under<ItemsRepeater>(view!).Count(); var tall = s.ExtentHeight;
            for (int i = 0, rest = 12; i < 160 && rest > 0; i++) { await Task.Delay(200); if (s.ExtentHeight - tall >= 200 && !Says("Getting the details")) rest--; if (head.IsLoaded) most = Math.Max(most, Math.Abs(At() - from)); } await File.WriteAllTextAsync(Path.Combine(folder, $"scroll late {k}.txt"), $"late {k}: the page grew by {s.ExtentHeight - tall:0} px while reading, what was read moved by {most:0} px"); if (s.ExtentHeight - tall < 200) Note("broke", "late" + k + "2", $"late {k}: nothing came, so this proves nothing"); if (most > 3) Note("shakes", "late" + k, $"late {k}: what you read moves by {most:0} px when the rest arrives"); Back(); await Task.Delay(600); looked++;
            if ((await Engine.Get($"list?kind={k}&src=find", Wire.Default.ListData))?.Tiles.Skip(4).FirstOrDefault() is not { } u) continue; Page(u); await Until(() => Says("About"), 4000); await Until(() => !Says("Getting the details"), 30000); await Task.Delay(1500); if (Under<ScrollViewer>(view!).First(v => v.ScrollableHeight > 20 && v.HorizontalScrollMode == ScrollMode.Disabled) is { VerticalOffset: > 1 } moved) Note("shakes", "top" + k, $"late {k}: the page scrolled to {moved.VerticalOffset:0} by itself"); Back(); await Task.Delay(600);
        }
        async Task Clean() { Shut(); while (past.Count > 0) { Back(); await Task.Delay(200); } await Task.Delay(400); }
        if (On("sections")) foreach (var k in new[] { "home", "movie", "game", "music" }) { await Clean(); Go(k); await Task.Delay(5000); await Shake("section " + k); }
        if (On("titles")) foreach (var k in new[] { "anime", "game", "tv", "music" }) { await Clean(); if ((await Engine.Get($"list?kind={k}&src=mine", Wire.Default.ListData))?.Tiles.FirstOrDefault() is not { } t) continue; Page(t); await Task.Delay(2500); await Until(() => !Says("Getting the details"), 30000); await Task.Delay(1500); await Shake("page " + k); }
        if (On("others"))
        {
            await Clean(); List("kind=movie&src=mine"); await Task.Delay(3000); await Shake("list"); await Clean(); Push(new SearchView("")); await Task.Delay(3000); await Shake("search");
            await Clean(); Push(new ProfileView()); await Task.Delay(3500); await Shake("profile"); await Clean(); Accounts(); await Task.Delay(3000); await Shake("accounts"); await Clean();
        }
    }
    delegate bool Kid(nint h, nint l);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(nint h, Kid e, nint l); [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(nint h, StringBuilder b, int n); [DllImport("user32.dll")] static extern bool PostMessage(nint h, uint m, nint w, nint l);
}
#endif
