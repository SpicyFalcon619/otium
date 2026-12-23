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
        await Task.Delay(wait); var a = See(); Push(anew); await Task.Delay(3500); var b = See(); Back(); await Task.Delay(700); var n = 0;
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
            await Clean(); Go("home"); await Task.Delay(2500); Push(() => new ProfileView()); await Task.Delay(2500);
            if (Shown_(t => t.Id is not null && t.Kind is not "music") is { } a) { Page(a); if (await Tap("Rate it 2 of 10", "rate, then back to the profile")) { await Task.Delay(1500); Back(); await Same("rate, then back to the profile", () => new ProfileView(), 2500, true); } }
            Settings("profile"); await Task.Delay(1500); await Engine.Post("profile", new Ask { Name = "Zoe" }); if (Under<TextBox>(view!).FirstOrDefault(x => x.PlaceholderText == "Your name") is { } n) { n.Text = "Mira"; n.Focus(FocusState.Programmatic); await Task.Delay(200); SearchButton.Focus(FocusState.Programmatic); await Task.Delay(1200); } Back(); await Same("a new name, then back to the profile", () => new ProfileView(), 2500, true);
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
            await Clean(); Go("home"); await Task.Delay(1500); Push(() => new SearchView("")); await Until(() => Shown_(_ => true) is not null, 8000); await Task.Delay(1000);
            if (Shown_(t => t.Id is null && !t.Mine) is { } c) { Page(c); if (await Tap(c.Kind == "game" ? "Add to wishlist" : "Add to plan", "add from the search, then back")) { await Task.Delay(1500); Back(); await Same("add from the search, then back", () => new SearchView("")); } }
        });
        void Must(bool ok, string what) { if (ok) did.Add(what); else Note("wrong", what, what); }
        async Task<FunView?> Fun_() { await Clean(); Go("fun"); await Until(() => view is FunView { Peek.Count: > 0 }, 15000); await Task.Delay(2500); return view as FunView; }
        async Task<bool> Lands(FunView f, string what) { var ms = await Until(() => f.Peek is { Won: not null, Busy: false }, 12000); await Task.Delay(2600); if (ms < 0) { Note("broke", what, what + ": the reel never came to rest"); return false; } Must(f.Peek.Won!.Title == f.Peek.Shown?.Title && Says(f.Peek.Won.Title), $"{what}: the name under the reel is the cover in the middle"); did.Add($"{what} after {ms} ms"); return true; }
        if (On("shuffle")) await Do_("shuffle", async () =>
        {
            if (await Fun_() is not { } f) { Note("broke", "fun", "no Lounge"); return; } await Walk("fun, at rest", 2); Under<ScrollViewer>(f).First().ChangeView(null, 0, null, true); await Task.Delay(400);
            await Tap("Shuffle", "shuffle"); await Task.Delay(700); await Save(await Shoot(), "fun, spinning"); if (await Lands(f, "shuffle")) await Look_("fun, landed"); var first = f.Peek.Won; await Tap("Shuffle again", "shuffle again"); await Task.Delay(300); await Save(await Shoot(), "fun, off again"); await Lands(f, "shuffle again"); Must(first?.Title != f.Peek.Won?.Title, "the second one is another one");
            await Tap("Something new", "something new"); await Task.Delay(2500); await Tap("Shuffle", "shuffle something new"); if (await Lands(f, "something new")) { await Look_("fun, something new"); var t = f.Peek.Won!; await Tap(t.Kind == "game" ? "Add to wishlist" : "Add to plan", "add the picked one"); var told = await Until(() => undo is not null && ToastText.Text.Contains(t.Title), 15000); did.Add($"added after {told} ms"); Must(told >= 0, "it says that it was added, and offers to take it back"); Must(Knob(t.Kind == "game" ? "On your wishlist" : "On your plan") is { IsEnabled: false }, "the button says it is on the plan"); OnToast(this, new()); await Task.Delay(1500); Must(Knob("Not for me") is { Visibility: Visibility.Visible }, "taken back, it can be turned down"); await Tap("Not for me", "turn the picked one down"); await Task.Delay(600); await Lands(f, "after not for me"); Must(f.Peek.Won?.Key != t.Key, "what was turned down is not picked again"); }
            var stays = f.Peek.Won; await Tap("More about it", "its page"); await Task.Delay(3500); Must(view is TitleView, "its page opens"); Back(); await Task.Delay(1500); Must(view == f && f.Peek.Won == stays && Says(stays!.Title), "back from its page the same one is there"); await Look_("fun, back from a page");
            await Tap("Worth another time", "again"); await Task.Delay(1500); foreach (var (box, item) in new[] { ("What", "Books"), ("What", "Movies"), ("Genre", "Drama"), ("What", "Music") }) { var b = Under<ComboBox>(view!).First(c => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(c) == box); var had = f.Peek.Count; if (b.Items.OfType<ComboBoxItem>().FirstOrDefault(i => (i.Content as string)?.StartsWith(item) == true) is not { } one) { Note("wrong", "box" + item, $"{box} has no {item}"); continue; } b.SelectedItem = one; await Task.Delay(2500); if (box == "Genre") Must(f.Peek.Count > 0 && f.Peek.Count < had && (one.Content as string)!.Contains($"({f.Peek.Count:N0})"), $"the genre leaves as many as it says ({one.Content}, {f.Peek.Count} of {had})"); await Look_($"fun, {item}"); }
            await Tap("Shuffle", "shuffle songs"); if (await Lands(f, "songs")) await Look_("fun, a song landed");
        });
        if (On("duel")) await Do_("duel", async () =>
        {
            await Fun_(); await Tap("This or that", "this or that"); await Until(() => Says("Round of 16"), 9000); await Task.Delay(2500); Must(Says("Round of 16"), "sixteen titles meet"); await Look_("duel"); var g = (IScreen)view!;
            g.Key(Windows.System.VirtualKey.Left); await Task.Delay(200); await Save(await Shoot(), "duel, one goes"); await Task.Delay(1500); Must(Knob("Take the last one back") is { Visibility: Visibility.Visible }, "a choice can be taken back"); var second = Under<Button>(view!).Where(b => ToolTipService.GetToolTip(b) is string).Select(b => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(b)).ToList();
            await Tap("Take the last one back", "take back"); await Task.Delay(1200); g.Key(Windows.System.VirtualKey.Left); await Task.Delay(1500); Must(Under<Button>(view!).Where(b => ToolTipService.GetToolTip(b) is string).Select(b => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(b)).SequenceEqual(second), "after taking it back the game goes on as before");
            for (var i = 0; i < 30 && !Says(" wins"); i++) { if (Says("The final")) { await Task.Delay(900); await Look_("duel, the final"); } g.Key(i % 2 == 0 ? Windows.System.VirtualKey.Right : Windows.System.VirtualKey.Left); await Task.Delay(1100); } await Task.Delay(2500); Must(Says(" wins"), "one is left"); await Look_("duel, the winner"); var won = Under<TextBlock>(view!).First(t => t.Text.EndsWith(" wins")).Text[..^5];
            await Tap("Make it a favourite", "a favourite"); await Task.Delay(1200); Must(Knob("One of your favourites") is not null, "the winner is a favourite now"); Back(); await Task.Delay(2500); Must(See().There.Any(x => x == "Your winners / " + won), "the winner stands under the games"); await Walk("fun, with a winner", 3);
            await Lst("kind=movie&src=mine&status=planned"); await Look_("list with the button"); await Tap("Pick one for me", "pick from a list"); await Task.Delay(1500); if (view is FunView f && await Lands(f, "out of a list")) await Look_("picked out of a list"); Back(); await Task.Delay(900); Must(view is ListView_, "back at the list");
        });
        foreach (var song in new[] { false, true }) if (On(song ? "song" : "guess")) await Do_(song ? "song" : "guess", async () =>
        {
            var name = song ? "Guess the song" : "Guess it"; await Fun_(); await Tap(name, name); if (view is not QuizView q) { Note("broke", name, name + " does not open"); return; } await Save(await Shoot(), name + ", asking"); var ms = await Until(() => q.Peek.Open, 30000); did.Add($"{name}: first question after {ms} ms"); if (ms < 0) { Note("broke", name, name + ": no question"); await Look_(name + ", nothing"); return; }
            var i_ = (IScreen)q; void Answer(int by = 0) => i_.Key(Windows.System.VirtualKey.Number1 + (q.Peek.Now!.Right + by) % 4);
            await Task.Delay(5000); Must(q.Peek is { Worth: 5, Open: true, Playing: false }, "left alone, the question waits as it is"); await Look_(name + ", worth 5");
            if (song)
            {
                await Tap("Play 1 second", "one second"); await Task.Delay(450); Must(q.Peek.Playing, "it plays"); await Until(() => !q.Peek.Playing, 6000); Must(q.Peek.Heard is > 0.9 and < 1.5, $"it stops after a second ({q.Peek.Heard:0.00})"); await Task.Delay(2500); Must(q.Peek is { Playing: false, Worth: 5 }, "and stays silent");
                await Tap("Give me 5 seconds", "five seconds"); await Task.Delay(1500); await Look_(name + ", five seconds"); await Until(() => !q.Peek.Playing, 9000); Must(q.Peek.Heard is > 4.9 and < 5.6 && q.Peek.Worth == 4, $"then after five ({q.Peek.Heard:0.00}, worth {q.Peek.Worth})"); await Tap("Give me 10 seconds", "ten seconds"); await Task.Delay(900); await Tap("Stop", "stop it"); Must(!q.Peek.Playing, "it can be stopped");
            }
            else { await Tap("Show me more", "more"); await Tap("Show me more", "and more"); await Task.Delay(900); Must(q.Peek.Worth == 3, "each step costs a point"); await Look_(name + ", worth less"); }
            var worth = q.Peek.Worth; Answer(); await Task.Delay(1400); Must(q.Peek.Sum == worth, $"the right answer counts {worth} ({q.Peek.Sum})"); await Look_(name + ", right"); var held = q.Peek.Now; await Task.Delay(4500); Must(q.Peek.Now == held && Knob("Next") is { Visibility: Visibility.Visible }, "the answer stays until you go on");
            await Tap("Next", "next"); await Until(() => q.Peek.Open, 15000); Answer(1); await Task.Delay(1400); await Look_(name + ", wrong"); Must(q.Peek.Sum == worth, "a wrong answer counts nothing"); await Tap("Next", "next"); await Until(() => q.Peek.Open, 15000); await Tap("Show the answer", "give up"); await Task.Delay(900); Must(q.Peek.Sum == worth, "giving up counts nothing");
            for (var i = 0; i < 14 && !Says("points, "); i++) { if (await Until(() => q.Peek.Open || Knob("Next") is { Visibility: Visibility.Visible } || Knob("See the result") is { Visibility: Visibility.Visible } || Says("points, "), 20000) < 0) break; if (q.Peek.Open) { Answer(); await Task.Delay(350); } await Tap(Knob("Next") is { Visibility: Visibility.Visible } ? "Next" : "See the result", "on"); await Task.Delay(450); } await Task.Delay(3000);
            Must(Says("points, "), name + " comes to an end"); await Look_(name + ", the end"); Must(Sound.Now is null && !q.Peek.Playing, "no song plays on");
            await Tap("New to me", "titles you have not seen"); await Task.Delay(700); var fresh = await Until(() => q.Peek.Open, 30000); did.Add($"new ones after {fresh} ms"); Must(fresh >= 0 && q.Peek.Now!.Tile.Id is null or { Length: > 0 }, "it also asks about what you do not know"); await Task.Delay(500); await Look_(name + ", new to me"); await Tap("Show the answer", "show it"); await Task.Delay(1500); await Look_(name + ", new, shown");
            if (q.Peek.Now!.Tile.Id is null) { await Tap(song ? "Save it" : q.Peek.Now.Tile.Kind == "game" ? "Add to wishlist" : "Add to plan", "keep it"); Must(await Until(() => q.Peek.Now!.Tile.Id is not null, 9000) >= 0, "what you did not know can go on your plan"); }
            await Tap(song ? "My songs" : "Titles I know", "back to what you know"); await Until(() => q.Peek.Open, 30000); Back(); await Task.Delay(2500); Must(Says("Your best: "), "the best score stands on the card");
        });
        // In three parts, so each one ends in time: covers-tv, covers-game, covers-rest.
        if (On("covers-tv") || On("covers-game") || On("covers-rest")) await Do_("covers", async () =>
        {
            List<Tile> Offers(string shape) => [.. Under<ItemsRepeater>(view!).Where(r => r.ItemsSource is IEnumerable<Tile>).SelectMany(r => (IEnumerable<Tile>)r.ItemsSource).Where(t => t.Shape == shape && t.Do is not null)];
            foreach (var kind in new[] { "tv", "game" }.Where(k => On("covers-" + k)))
            {
                await Lst($"kind={kind}&src=mine"); if (Shown_(t => t.Poster is not null) is not { } t) { Note("broke", "covers" + kind, "no " + kind); continue; } var first = t.Cover; Page(t); await Task.Delay(6000);
                if (!await Tap("Choose another cover", "choose a cover")) continue; await Task.Delay(600); await Look_($"covers of a {kind}, asking"); if (await Until(() => Offers("sheet").Count > 1, 25000) < 0) { Note("wrong", "covers" + kind, "no other cover for " + t.Title); continue; } await Task.Delay(2500); await Look_($"covers of a {kind}");
                var pick = Offers("sheet").First(o => o.Url != "" && !o.Mine); pick.Do!(pick); await Task.Delay(1200); Must(pick.Mine && Offers("sheet").Count(o => o.Mine) == 1 && Knob("Back to the usual one") is { Visibility: Visibility.Visible }, $"{t.Title}: the tick goes to the cover you chose"); await Look_($"covers of a {kind}, one chosen");
                var undo = ToastButton.Visibility == Visibility.Visible; Must(undo, "it can be taken back"); await Tap("Big picture", "the big picture"); await Task.Delay(1800); await Look_($"big pictures of a {kind}"); var scene = Offers("shot").FirstOrDefault(o => o.Url != "" && !o.Mine); if (scene is not null) { scene.Do!(scene); await Task.Delay(1200); Must(scene.Mine, "a big picture is chosen"); }
                Back(); await Task.Delay(3000); Must(view is TitleView, "back on the page"); await Look_($"page of a {kind} with another cover"); Back(); await Until(() => Shown_(x => x.Id == t.Id) is not null, 9000); await Task.Delay(2500);
                Must(Shown_(x => x.Id == t.Id) is { } now && Art.Same(now.Cover, pick.Url) && !Art.Same(now.Cover, first), $"{t.Title} wears it on the list"); await Look_($"list of a {kind} with another cover");
                Push(() => new CoverView(t)); await Until(() => Offers("shot").Count > 0, 25000); await Task.Delay(1500); if (Offers("shot").FirstOrDefault() is { } cut) { cut.Do!(cut); if (await Until(() => over is Crop, 15000) < 0) Note("wrong", "cut" + kind, "no window to cut a scene"); else { await Task.Delay(900); await Look_("cut a cover from a scene"); Hit(Under<Button>(Above).First(b => b.Content as string == "Use this cover")); await Until(() => over is null, 9000); await Task.Delay(2000); await Look_("covers with one of yours"); Must(Offers("sheet").First() is { Mine: true, Title: "From this PC" } , "the piece you cut is worn"); } }
                await Tap("Back to the usual one", "the usual cover"); await Task.Delay(1200); Must(Offers("sheet").FirstOrDefault(o => o.Mine)?.Url == "", "the usual one is ticked again"); Back(); await Task.Delay(3500); Must(Shown_(x => x.Id == t.Id) is { } old && Art.Same(old.Cover, first), $"{t.Title} wears the usual one again ({Shown_(x => x.Id == t.Id)?.Cover} was {first})");
            }
            if (On("covers-rest")) foreach (var (what, t) in new[] { ("a manga", new Tile { Key = "anilist-30013", Kind = "manga", Title = "One Piece" }), ("a song", new Tile { Key = "deezer-138547415", Kind = "music", Title = "Creep" }), ("a book", new Tile { Key = "ol-OL45804W", Kind = "book", Title = "Fantastic Mr Fox" }) }) { await Clean(); Wear(t); await Until(() => Offers(t.Kind == "music" ? "plate" : "sheet").Count > 1, 25000); await Task.Delay(3000); await Walk("covers of " + what, 2); }
        });
        // Dark, light and back, with screens open behind Settings; and the Lounge switched off and on.
        if (On("themes")) await Do_("themes", async () =>
        {
            static double Bright(Windows.UI.Color c) => (c.R + c.G + c.B) / 765.0;
            async Task Theme(string to, string name) { Settings("look"); await Task.Delay(1500); await Tap(to, "the theme " + to); await Task.Delay(1500); await Look_("settings, " + name); Back(); await Task.Delay(3500); }
            await Sect("movie"); await Theme("Light", "light"); Must(Prefs.Light && view is SectionView && Bright(((IScreen)view!).Ground) > 0.85, $"light: the page behind Settings is light ({((IScreen)view!).Ground})"); await Walk("movies turned light", 2);
            await Lst("kind=movie&src=mine"); if (Shown_(_ => true) is { } t) { Page(t); await Task.Delay(6000); await Look_("page in light"); await Theme("Dark", "dark"); Must(!Prefs.Light && view is TitleView && Bright(((IScreen)view!).Ground) < 0.2, $"dark: the title page behind Settings is dark ({((IScreen)view!).Ground})"); await Walk("page turned dark", 2); Back(); await Task.Delay(3000); Must(view is ListView_ && Bright(((IScreen)view!).Ground) < 0.2, "and the list under it"); await Look_("list turned dark"); }
            await Clean(); await Theme("As in Windows", "as in Windows"); Must(Prefs.Light == new Windows.UI.ViewManagement.UISettings().GetColorValue(Windows.UI.ViewManagement.UIColorType.Background) is { R: > 128 }, "as in Windows");
            async Task Switch_(bool on) { Settings("order"); await Task.Delay(1500); Under<ToggleSwitch>(view!).First(x => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(x) == "Fun").IsOn = on; await Task.Delay(1500); }
            Go("fun"); await Task.Delay(3000); await Switch_(false); Must(Place("fun") < 0, "the Lounge leaves the bar"); Back(); await Task.Delay(2500); Must(view is not FunView && mode != "fun", $"and nobody is left standing in it ({mode})"); await Look_("without Fun"); await Switch_(true);
            Go("book"); await Task.Delay(2500); Settings("order"); await Task.Delay(1500); var books = Under<ToggleSwitch>(view!).First(x => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(x) == "Books"); books.IsOn = false; await Task.Delay(1500); Back(); await Task.Delay(2500); Must(mode == "home" && view is SectionView, $"the same with Books ({mode})"); Settings("order"); await Task.Delay(1500); Under<ToggleSwitch>(view!).First(x => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(x) == "Books").IsOn = true; await Task.Delay(1200); Must(Place("fun") >= 0, "Fun comes back"); await Clean();
            Prefs.Set(new Ask { Start = "fun" }); await Task.Delay(800); Home(); await Task.Delay(1500); Must(view is FunView, "Otium can open with Fun");
        });
        // Many draws in a row must not eat the memory.
        if (On("spins")) await Do_("spins", async () =>
        {
            static long Use() { GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect(); using var p = Process.GetCurrentProcess(); return p.PrivateMemorySize64 >> 20; }
            Go("fun"); await Task.Delay(4000); var use = new List<long> { Use() }; for (var i = 0; i < 9 && view is FunView f; i++) { if (await Until(() => !f.Peek.Busy, 9000) < 0) break; f.Key(Windows.System.VirtualKey.Space); if (f.Peek.Busy == false) Hit(Under<Button>(f).First(b => b.Content as string is "Shuffle" or "Shuffle again")); await Until(() => !f.Peek.Busy && f.Peek.Won is not null, 9000); await Task.Delay(700); if (i % 3 == 2) use.Add(Use()); }
            Must(use.Count == 4 && use[^1] - use[1] < 60, $"nine draws: {string.Join(", ", use)} MB");
        });
        // Every choice in Settings, chosen as a person would, and then the screens that were open behind it.
        if (On("choices")) await Do_("choices", async () =>
        {
            double Cover() => Under<Button>(view!).Where(b => b.DataContext is Tile { Shape: "tall" } && b.ActualWidth > 0).Select(b => b.ActualWidth).FirstOrDefault();
            List<string> Rows_() => Under<ItemsRepeater>(view!).Select(r => r.ItemsSource).OfType<IEnumerable<Row>>().SelectMany(r => r).Select(r => r.Title ?? "").ToList();
            async Task Behind(string part, Func<Task> then) { Settings(part); await Task.Delay(1800); await then(); await Task.Delay(900); Back(); await Until(() => Shown_(_ => true) is not null, 9000); await Task.Delay(1500); }
            Windows.UI.Color Ink_() => ((SolidColorBrush)Application.Current.Resources["Accent"]).Color;

            await Lst("kind=movie&src=mine"); Must(Cover() == 156, $"covers are medium at first ({Cover()})");
            await Behind("look", async () => { await Tap("Large", "large covers"); await Task.Delay(700); await Look_("large covers"); }); var big = Cover(); Must(big > 170, $"large covers after going back ({big})"); await Look_("list with large covers");
            await Sect("home"); await Walk("home with large covers", 3); await Sect("movie"); await Walk("movies with large covers", 2);
            await Behind("look", async () => await Tap("Small", "small covers")); var small = Cover(); Must(small is > 90 and < 145, $"small covers after going back ({small})"); await Look_("movies with small covers");
            await Behind("look", async () => await Tap("Medium", "medium covers")); Must(Cover() == 156, $"medium covers again ({Cover()})");

            var was = Ink_(); await Behind("look", async () => { Hit(Under<RadioButton>(view!).First(b => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(b) == Prefs.Colours[5].Item1)); await Task.Delay(700); await Look_("another accent"); }); Must(Ink_() == Prefs.Read(Prefs.Colours[5].Item2) && Ink_() != was, "the accent changes at once"); Push(() => new ProfileView()); await Task.Delay(3000); await Look_("profile in another accent"); Back(); await Task.Delay(500);
            await Behind("look", async () => { await Tap("Always plain", "pages that stay plain"); }); Must(((IScreen)view!).Ground == (Prefs.Light ? Prefs.Room : Prefs.Dark), $"pages stay plain ({((IScreen)view!).Ground})"); await Look_("movies, always plain"); await Behind("look", async () => { await Tap("From the picture", "pages in the colour of their picture"); Hit(Under<RadioButton>(view!).First(b => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(b) == Prefs.Colours[0].Item1)); });

            await Sect("home"); var first = Rows_(); await Behind("order", async () => { Under<ToggleSwitch>(view!).First(x => Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(x) == "Books").IsOn = false; await Task.Delay(1500); Must(Place("book") < 0, "a section that is off leaves the bar"); });
            Must(!Rows_().Any(r => r.Contains("book", StringComparison.OrdinalIgnoreCase)), "and its rows leave Home"); var on = State.Kinds.ToList();
            await Behind("order", async () => { Under<Sorter>(view!).First().Move(2, 0); await Task.Delay(1500); }); Must(State.Kinds.Count == on.Count && State.Kinds[0] == on[2] && (string)((RadioButton)Tabs.Children[1]).Tag == on[2], $"a section moved to the front is first in the bar ({string.Join(' ', State.Kinds)})");
            await Behind("order", async () => { Under<Sorter>(view!).Last().Move(1, 0); await Task.Delay(1200); }); var next = Rows_(); Must(next.Count > 3 && !next.SequenceEqual(first), $"the rows of Home follow ({string.Join(", ", next.Take(4))})");
            await Behind("order", async () => { await Tap("Back to the usual order", "usual order"); await Task.Delay(2000); }); Must(State.Kinds.Count == 7 && State.Kinds[0] == "movie" && Rows_().Take(4).SequenceEqual(first.Take(4)), $"the usual order comes back ({string.Join(", ", Rows_().Take(4))})");

            await Sect("movie"); await Save(await Shoot(), "to cut"); var file = Directory.GetFiles(folder, "*to cut*").First(); Settings("profile"); await Task.Delay(2500); await Crop.Open(file, true); await Task.Delay(1200); Hit(Under<Button>(Above).First(b => b.Content as string == "Use this picture")); await Task.Delay(2500);
            Must(State.Pic.StartsWith("face-") && Prefs.Own(State.Pic) is not null && over is null, $"the cut picture is yours ({State.Pic})"); await Look_("settings with a picture"); await Crop.Open(file, false); await Task.Delay(1200); Hit(Under<Button>(Above).First(b => b.Content as string == "Use this banner")); await Task.Delay(2500); Must(State.Banner.StartsWith("banner-"), $"the cut banner is yours ({State.Banner})");
            await Look_("settings with a banner"); Push(() => new ProfileView()); await Task.Delay(3000); await Look_("profile with picture and banner"); await Portrait.Drop(true); await Portrait.Drop(false); await Task.Delay(1500); Must(State.Pic == "" && State.Banner == "auto" && Directory.GetFiles(Path.Combine(State.Home, "data", "me")).Length == 0, "taken off again, and nothing is left behind"); await Clean();

            // deep: list, page, page, then a new cover size; every screen on the way back has it
            await Lst("kind=tv&src=mine"); if (Shown_(_ => true) is { } t) { Page(t); await Task.Delay(6000); Settings("look"); await Task.Delay(1200); await Tap("Large", "large covers, deep"); await Task.Delay(500); Back(); await Task.Delay(5000); var wide = Cover(); Must(view is TitleView && wide is 0 or > 170, $"a page remade ({wide})"); Back(); await Task.Delay(3000); Must(view is ListView_ && Cover() > 170, $"the list under it remade ({Cover()})"); Prefs.Set(new Ask { Covers = "medium" }); }
            await Lst("kind=tv&src=mine"); if (Shown_(_ => true) is { } u) { Page(u); await Task.Delay(1500); Hit(Brand); await Task.Delay(1500); Must(past.Count == 0 && mode == "home" && view is SectionView, "the name in the bar leads Home"); }

            foreach (var (from, to) in new (string, string?)[] { ("https://store.steampowered.com/app/1091500/Cyberpunk_2077/", "steam://store/1091500"), ("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT", "spotify:track:4cOdK2wGLETKBW3PvgPWqT"), ("https://open.spotify.com/intl-de/album/4LH4d3cOWNNsVw41Gqt2kv?si=x", "spotify:album:4LH4d3cOWNNsVw41Gqt2kv"), ("https://store.epicgames.com/en-US/p/fortnite", "com.epicgames.launcher://store/p/fortnite"), ("https://store.epicgames.com/en-US/free-games", null), ("https://store.epicgames.com/en-US/browse?q=x", null), ("https://store.steampowered.com/app/12%2034", null), ("https://open.spotify.com.evil.example/track/1", null), ("https://boxd.it/abc", null) })
                Must(Apps.Link(new Uri(from)) == to, $"{from} opens {to ?? "in the browser"} (is {Apps.Link(new Uri(from)) ?? "browser"})");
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
        if (On("still"))                                                    // a button that is made anew or greyed out under the finger never moves the page, and the keyboard stays in its line
        {
            ScrollViewer Long() => Under<ScrollViewer>(view!).First(v => v.HorizontalScrollMode == ScrollMode.Disabled && v.Content is Panel);
            async Task Click(string what, ButtonBase b, double down)
            {
                var s = Long(); s.ChangeView(null, down, null, true); await Task.Delay(400); b.Focus(FocusState.Programmatic); await Task.Delay(400); var line = b.Parent; var from = s.VerticalOffset; var most = 0.0; Hit(b);
                for (var i = 0; i < 60; i++) { await Task.Delay(50); most = Math.Max(most, Math.Abs(s.VerticalOffset - from)); }
                if (most > 3) Note("shakes", "still" + what, $"{what}: the page scrolls by {most:0} px"); var at = Microsoft.UI.Xaml.Input.FocusManager.GetFocusedElement(Root.XamlRoot) as FrameworkElement;
                if (!ReferenceEquals(at?.Parent, line)) Note("shakes", "keys" + what, $"{what}: the keyboard went to {at?.GetType().Name} {(at as ContentControl)?.Content} {(at?.DataContext as Tile)?.Title}"); did.Add($"{what}: from {from:0}, moved {most:0}, keyboard on {(at as ContentControl)?.Content}"); looked++;
            }
            foreach (var k in new[] { "movie", "game" }) { await Clean(); if ((await Engine.Get($"list?kind={k}&src=find", Wire.Default.ListData))?.Tiles.Skip(5).FirstOrDefault() is not { } t) continue; Page(t); await Until(() => Says("About"), 6000); await Until(() => !Says("Getting the details"), 30000); await Task.Delay(1500); if (Knob(k == "game" ? "Add to wishlist" : "Add to plan") is { } b) await Click("page " + k, b, 100); else Note("broke", "still" + k, $"still {k}: no button to add"); }
            await Clean(); foreach (var t in ((await Engine.Get("list?kind=tv&src=mine&status=in_progress", Wire.Default.ListData))?.Tiles ?? []).Take(6)) { Page(t); if (await Until(() => Knob("I watched it") is { ActualWidth: > 0 }, 15000) >= 0) { await Task.Delay(2500); var b = Knob("I watched it")!; var y = b.TransformToVisual(Root).TransformPoint(default).Y; await Click("episode", b, Math.Max(0, y - 300)); break; } await Clean(); }
            await Clean(); var tried = 0; foreach (var q in ((await Engine.Get("list?kind=movie&src=find", Wire.Default.ListData))?.Tiles ?? []).Skip(8).Take(4)) { tried++; Push(() => new SearchView(q.Title)); if (await Until(() => Knob("Add to plan") is { ActualWidth: > 0 }, 12000) >= 0) { await Task.Delay(1500); await Click("search " + q.Title, Knob("Add to plan")!, 0); tried = -1; break; } did.Add($"search {q.Title}: {string.Join(" / ", Under<ButtonBase>(view!).Select(b => b.Content as string).Where(x => x?.Length > 1).Take(12))} // {string.Join(" / ", Under<TextBlock>(view!).Where(x => x.Visibility == Visibility.Visible && x.ActualWidth > 0 && x.Text.Length > 1).Select(x => x.Text).Take(30))} // {view!.GetType().Name} {Under<TextBox>(view!).FirstOrDefault()?.Text}"); await Clean(); } if (tried >= 0) Note("broke", "stillsearch", "still search: no button to add");
            await File.WriteAllLinesAsync(Path.Combine(folder, "did.txt"), did);
            await Clean();
        }
        if (On("again"))                                                    // one search after the other, with and without a page in between: every row that came is on the screen
        {
            async Task Look_(string what, string q)
            {
                var box = Under<TextBox>(view!).First(); box.Text = q; await Task.Delay(1500); await Until(() => !Says("Looking everywhere") && !Says("Still looking"), 30000); await Task.Delay(1500);
                var all = Under<ItemsRepeater>(view!).First(r => r.ItemsSource is IEnumerable<Row>); var rows = ((IEnumerable<Row>)all.ItemsSource).ToList(); var top = all.TransformToVisual(Root).TransformPoint(default).Y; var y = top; var want = 0; foreach (var r in rows) { if (y < Root.ActualHeight - 40) want++; y += r.Height + Row.Around; }
                var there = Enumerable.Range(0, rows.Count).Count(i => all.TryGetElement(i) is FrameworkElement { ActualHeight: > 20 }); did.Add($"{what}: {rows.Count} rows came, {want} fit the window from {top:0}, {there} are drawn, the list is {all.ActualHeight:0} high of {y - top:0}"); if (there < want) Note("broke", "again" + what, $"{what}: {there} of {want} rows are drawn"); looked++;
            }
            foreach (var between in new[] { false, true })
            {
                await Clean(); Push(() => new SearchView("")); await Task.Delay(2500); var n = between ? "after a page" : "straight on"; await Look_(n + ", first", "breaking bad");
                if (between && Knob("Open") is { } o) { Hit(o); await Task.Delay(6000); Back(); await Task.Delay(1500); }
                await Look_(n + ", second", "the return of the king"); await Look_(n + ", third", "random access memories");
            }
            await Clean(); await File.WriteAllLinesAsync(Path.Combine(folder, "did.txt"), did);
        }
        if (On("sections")) foreach (var k in new[] { "home", "movie", "game", "music", "fun" }) { await Clean(); Go(k); await Task.Delay(5000); await Shake("section " + k); }
        if (On("titles")) foreach (var k in new[] { "anime", "game", "tv", "music" }) { await Clean(); if ((await Engine.Get($"list?kind={k}&src=mine", Wire.Default.ListData))?.Tiles.FirstOrDefault() is not { } t) continue; Page(t); await Task.Delay(2500); await Until(() => !Says("Getting the details"), 30000); await Task.Delay(1500); await Shake("page " + k); }
        if (On("others"))
        {
            await Clean(); List("kind=movie&src=mine"); await Task.Delay(3000); await Shake("list"); await Clean(); Push(() => new SearchView("")); await Task.Delay(3000); await Shake("search");
            await Clean(); Push(() => new ProfileView()); await Task.Delay(3500); await Shake("profile"); await Clean(); foreach (var p in new[] { "look", "order", "accounts" }) { Settings(p); await Task.Delay(3000); await Shake("settings " + p); await Clean(); }
        }
    }
    delegate bool Kid(nint h, nint l);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(nint h, Kid e, nint l); [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(nint h, StringBuilder b, int n); [DllImport("user32.dll")] static extern bool PostMessage(nint h, uint m, nint w, nint l);
}
#endif
