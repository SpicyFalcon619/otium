#if DEBUG
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Text;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.Foundation;
using Windows.Graphics.Imaging;

namespace Otium;

/// Test builds only. Set EH_AUDIT to a folder: the app walks through its own screens, puts every control into each of its states, takes a real picture
/// and writes down what cannot be read, what does not react to the mouse, what is cut off and what lies on top of something else.
public sealed partial class MainWindow
{
    sealed record Pic(byte[] Px, int W, int H, double Scale);
    readonly Dictionary<string, (int N, string Line)> faults = []; string folder = ""; int looked; readonly HashSet<string> kindsSeen = [];

    async Task Tour(string where)
    {
        folder = where; Directory.CreateDirectory(folder); var only = Environment.GetEnvironmentVariable("EH_AUDIT_ONLY")?.Split(','); var kinds = Environment.GetEnvironmentVariable("EH_AUDIT_KINDS")?.Split(',') ?? ["movie", "tv", "anime", "game", "manga", "book", "music"];
        if (Environment.GetEnvironmentVariable("EH_AUDIT_SIZE")?.Split('x') is [var w, var h]) { var k = GetDpiForWindow(WinRT.Interop.WindowNative.GetWindowHandle(this)) / 96.0; AppWindow.Resize(new((int)(int.Parse(w) * k), (int)(int.Parse(h) * k))); }
        async Task Part(string name, Func<Task> go) { if (only is not null && !only.Contains(name)) return; try { await go(); } catch (Exception e) { Note("broke", name, name + ": " + e.GetType().Name + " " + e.Message + " " + e.StackTrace?.Split('\n').FirstOrDefault(l => l.Contains("MainWindow"))?.Trim()); } }
        async Task Clean() { foreach (var p in VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot)) p.IsOpen = false; Shut(); while (past.Count > 0) Back(); await Task.Delay(500); }
        async Task Find(string q) { Push(() => new SearchView("")); await Task.Delay(700); Under<TextBox>(view!).First().Text = q; await Task.Delay(12000); }
        await Task.Delay(4000);
        // A tour that finds nothing must prove that it can: one button is spoiled on purpose, and that has to be noticed.
        Say("Spoiled on purpose", () => Task.CompletedTask, "Cannot be read"); var ink = ToastButton.Foreground; ToastButton.Foreground = Toast.Background; await Task.Delay(900); await Look_("self"); ToastButton.Foreground = ink; Quiet(); await Task.Delay(400);
        var saw = faults.Any(f => f.Value.Line.Contains("Cannot be read")); faults.Clear(); if (!saw) Note("broke", "self", "the tour does not see a button whose text has the colour of its ground");
        await Part("caps", async () =>
        {
            var said = new StringBuilder(); foreach (var line in new[] { 0, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5 }) foreach (var size in new[] { 20.0, 25, 100 })
            {
                var t = Look.Caps("H", size); if (line > 0) t.LineHeight = size * line; t.HorizontalAlignment = HorizontalAlignment.Center; var g = new Grid { Width = 200, Height = 200, VerticalAlignment = VerticalAlignment.Top, Children = { t } }; Root.Children.Add(g); await Task.Delay(250); var p = await Alone(g); Root.Children.Remove(g);
                int first = -1, last = 0; for (var y = 0; y < p.H; y++) for (var x = 0; x < p.W; x++) if (p.Px[(y * p.W + x) * 4 + 1] > 150) { if (first < 0) first = y; last = y + 1; }
                var off = ((first + last) / 2.0 - p.H / 2.0) / p.Scale; said.AppendLine($"line {line} size {size}: {off:+0.00;-0.00} ({off / size:+0.000;-0.000})"); if (line == 0 && Math.Abs(off) > 0.6) Note("off centre", "caps" + size, $"big letters of size {size} stand {off:0.0} from the middle");
            }
            await File.WriteAllTextAsync(Path.Combine(folder, "caps.txt"), said.ToString());
        });
        var parts = Environment.GetEnvironmentVariable("EH_AUDIT_PARTS")?.Split(',', StringSplitOptions.RemoveEmptyEntries) ?? [];
        if (only?.Contains("acts") == true) await Part("acts", () => Acts(parts)); if (only?.Contains("scroll") == true) await Part("scroll", () => Wheels(parts));       // these change the library or need a mouse, so only when asked for
        // The short run after every push: every main screen opens and has words on it, in both themes, and the window closes by itself.
        if (only?.Contains("smoke") == true)
        {
            Pic? before = null;
            foreach (var theme in parts.Length > 0 ? parts : ["dark", "light"])
            {
                Prefs.Set(new Ask { Theme = theme }); await Task.Delay(1200); if (Prefs.Light != (theme == "light")) Note("broke", "theme", "the theme did not change to " + theme);
                foreach (var s in State.Kinds.Prepend("home").Append("fun").ToList()) await See(s, () => Go(s));
                await See("accounts", Accounts); await See("profile", Profile); await See("settings", () => Settings("look")); await See("notifications", Notices); await See("search", () => Push(() => new SearchView("")));
                if ((await Engine.Get("list?kind=movie&src=mine", Wire.Default.ListData))?.Tiles.FirstOrDefault() is { } film) await See("a title", () => Page(film)); else Note("broke", "list", "the list of films is empty");
                async Task See(string name, Action go)
                {
                    try
                    {
                        go(); for (var i = 0; i < 20 && Told() < 3; i++) await Task.Delay(250); await Task.Delay(700); looked++; var p = await Shoot(); await Save(p, $"{name} {theme}");
                        if (Told() < 3) Note("broke", name + theme, $"{name}, {theme}: nothing to read on it"); if (Empty(p)) Note("broke", name + theme + "x", $"{name}, {theme}: nothing is drawn"); if (before is { } b && b.Px.AsSpan().SequenceEqual(p.Px)) Note("broke", name + theme + "=", $"{name}, {theme}: the same picture as the screen before it"); before = p; TopOf($"{name}, {theme}", p);
                    }
                    catch (Exception e) { Note("broke", name + theme, $"{name}, {theme}: {e.GetType().Name} {e.Message}"); }
                    await Clean();
                }
                int Told() => Under<TextBlock>(view).Count(t => t.ActualHeight > 0 && t.Text.Trim() != "");
            }
        }
        // Art.Measure reads the size of a picture out of its first bytes: compared here with what Windows says, for every picture in the cache.
        if (only?.Contains("sizes") == true)
        {
            int same = 0, unknown = 0; var kinds_ = new Dictionary<string, int>();
            foreach (var f in Directory.EnumerateFiles(Art.Folder, "*.img"))
            {
                BitmapDecoder d; try { using var s = File.OpenRead(f).AsRandomAccessStream(); d = await BitmapDecoder.CreateAsync(s); } catch (Exception) { continue; }
                var (pw, ph) = Art.Measure(f); var kind = d.DecoderInformation.FriendlyName; kinds_[kind] = kinds_.GetValueOrDefault(kind) + 1;
                if (pw == 0) unknown++; else if (pw == d.PixelWidth && ph == d.PixelHeight) same++; else Note("broke", f, $"{Path.GetFileName(f)} ({kind}): {pw} x {ph}, Windows says {d.PixelWidth} x {d.PixelHeight}");
            }
            await File.WriteAllTextAsync(Path.Combine(folder, "sizes.txt"), $"{same} the same, {unknown} unknown; {string.Join(", ", kinds_.Select(k => k.Key + " " + k.Value))}");
        }
        // Pictures for the Microsoft Store: waits until every cover is there, and shows each screen at its best. EH_AUDIT_PARTS picks some of them.
        if (only?.Contains("shop") == true)
        {
            bool Want(string p) => parts.Length == 0 || parts.Contains(p); void Theme(string t) => Prefs.Set(new Ask { Theme = t });
            async Task Take(string name, int wait) { await Task.Delay(wait * 1000); looked++; await Save(await Shoot(), "shop " + name); }
            void Push_(string label) { if (Under<ButtonBase>(view!).FirstOrDefault(b => b.Content as string == label && b.ActualHeight > 0) is { } b) Hit(b); else Note("broke", label, $"no button \"{label}\""); }
            async Task Page_(string q, string kind, int wait)
            {
                Tile? There() => Under<ItemsRepeater>(view!).SelectMany(r => r.ItemsSource as IEnumerable<Row> ?? []).SelectMany(r => r.Tiles).FirstOrDefault(t => t.Kind == kind && t.Title.StartsWith(q));
                await Find(q); for (var i = 0; i < 30 && There() is null; i++) await Task.Delay(1000); if (There() is { } t) { Page(t); await Task.Delay(wait * 1000); } else Note("broke", q, q + " is not found");
            }
            Theme("dark"); await Task.Delay(800);
            if (Want("home")) { Go("home"); await Take("home", 9); }
            if (Want("series")) { if ((await Engine.Get("list?kind=tv&src=mine", Wire.Default.ListData))?.Tiles.FirstOrDefault(t => t.Title == "Loki") is { } own) { Page(own); await Take("series", 14); await Clean(); }
                await Page_("Avatar: The Last Airbender", "tv", 20); if (Under<ButtonBase>(view!).FirstOrDefault(b => b.Content as string == "Ratings map") is { } map) { Hit(map); await Task.Delay(1500); map.StartBringIntoView(new() { AnimationDesired = false, VerticalAlignmentRatio = 0.35 }); await Take("ratings map", 4); } else Note("broke", "map", "no ratings map"); await Clean(); }
            if (Want("lounge")) { Go("fun"); await Task.Delay(9000); Push_("Shuffle"); await Take("lounge", 9); }
            if (Want("game")) { Go("game"); await Take("games", 14); await Page_("Grand Theft Auto VI", "game", 16); await Take("a game", 0); await Clean(); }
            if (Want("world")) { List("kind=movie&src=all&lang=ko&sort=known"); await Take("films from everywhere", 24); await Clean(); }
            if (Want("light")) { Theme("light"); await Task.Delay(1000); Go("anime"); await Take("light", 12); Settings("look"); await Take("appearance", 5); await Clean(); }
        }
        await Part("sections", async () => { foreach (var s in kinds.Prepend("home")) { Go(s); await Task.Delay(3500); await Walk(s, 2); } });
        await Part("bar", async () =>
        {
            // The sections must have as much room on their left as on their right, whatever the window's width, and nothing may touch.
            var was = AppWindow.Size; var k = Root.XamlRoot.RasterizationScale; var said = new StringBuilder();
            foreach (var width in new[] { 820, 900, 1000, 1100, 1200, 1300, 1400, 1530 })
            {
                AppWindow.Resize(new((int)(width * k), was.Height)); await Task.Delay(900); Rect At(FrameworkElement e) => e.TransformToVisual(Root).TransformBounds(new(0, 0, e.ActualWidth, e.ActualHeight));
                var sun = Brand.Visibility == Visibility.Visible; double end = sun ? At(Brand).Right - 8 : 44, left = At(Tabs).X - end, right = At(SearchButton).X - At(Tabs).Right; said.AppendLine($"{width}: left {left:0.0} right {right:0.0} name {word.Visibility} search {SearchButton.Width}");
                if (right < 10 || left < 10 || sun && Math.Abs(left - right) > 3) Note("uneven", "bar" + width, $"at {width} the sections have {left:0} on the left and {right:0} on the right");
                await Look_("bar " + width);
            }
            await File.WriteAllTextAsync(Path.Combine(folder, "bar.txt"), said.ToString()); AppWindow.Resize(was); await Task.Delay(600);
            Go("home"); await Task.Delay(2500);
            Say("Version 9.9.9 is ready. It goes in when you close the app", () => Task.CompletedTask, "Restart now"); await Task.Delay(900); await Look_("toast with a button");
            Say("Brooklyn Nine-Nine is on your plan", () => Task.CompletedTask); await Task.Delay(900); await Look_("toast with undo"); Quiet(); await Task.Delay(500);
        });
        foreach (var src in new[] { "mine", "find" }) await Part("pages " + src, async () =>
        {
            foreach (var k in kinds)
                {
                    if ((await Engine.Get($"list?kind={k}&src={src}", Wire.Default.ListData))?.Tiles.FirstOrDefault(t => (t.Id ?? t.Key) is not null) is not { } t) continue;
                    Page(t); await Task.Delay(9000); await Walk($"page {k} {src}", 7); await Clean();
                }
        });
        await Part("lounge", async () =>
        {
            var was = AppWindow.Size; var k = Root.XamlRoot.RasterizationScale; List<Choice> some = [new() { Value = "movie", Label = "Movies" }, new() { Value = "tv", Label = "TV" }, new() { Value = "anime", Label = "Anime" }, new() { Value = "game", Label = "Games" }];
            foreach (var (w, h) in new[] { (880, 620), (1100, 720) })
            {
                AppWindow.Resize(new((int)(w * k), (int)(h * k))); await Task.Delay(700); Go("fun"); await Task.Delay(4000); await Walk($"lounge {w}", 2);
                foreach (var song in new[] { false, true }) { Push(() => new QuizView(song, some)); for (var i = 0; i < 30 && !((QuizView)view!).Peek.Open; i++) await Task.Delay(1000); await Look_($"{(song ? "song" : "guess")} {w}"); ((IScreen)view!).Key(Windows.System.VirtualKey.Number1); await Task.Delay(1500); await Look_($"{(song ? "song" : "guess")} {w}, answered"); await Clean(); }
                Push(() => new DuelView(some)); await Task.Delay(4000); await Look_($"this or that {w}"); await Clean();
            }
            AppWindow.Resize(was); await Task.Delay(600);
        });
        await Part("elsewhere", async () =>             // games Steam does not sell
        {
            foreach (var q in new[] { "Grand Theft Auto VI", "Bloodborne" })
            {
                await Find(q); if (Under<ItemsRepeater>(view!).SelectMany(r => r.ItemsSource as IEnumerable<Row> ?? []).SelectMany(r => r.Tiles).FirstOrDefault(t => t.Kind == "game" && t.Title.StartsWith(q)) is not { } t) { Note("broke", q, q + " is not found"); continue; }
                Page(t); await Task.Delay(16000); await Walk("page " + q, 9); await Clean();
            }
        });
        await Part("people", async () =>
        {
            await Find("christopher nolan"); await Walk("search person", 1);
            if (Under<ItemsRepeater>(view!).SelectMany(r => r.ItemsSource as IEnumerable<Row> ?? []).SelectMany(r => r.Tiles).FirstOrDefault(t => t.Key?.StartsWith("person") == true) is { } who) { Page(who); await Task.Delay(8000); await Walk("page person", 3); }
            await Clean();
        });
        await Part("search", async () => { Push(() => new SearchView("")); await Task.Delay(1500); await Walk("search empty", 1); await Clean(); await Find("dark"); await Walk("search", 2); await Clean(); await Find("qqzzxxyy"); await Walk("search nothing", 1); await Clean(); });
        await Part("lists", async () =>
        {
            foreach (var q in new[] { "kind=game&src=mine", "kind=movie&src=all" })
            {
                List(q); await Task.Delay(5000); await Walk("list " + q, 1);
                if (Under<ComboBox>(view!).FirstOrDefault() is { } c) { c.IsDropDownOpen = true; await Task.Delay(700); await Look_("drop-down"); c.IsDropDownOpen = false; await Task.Delay(300); }
                await Clean();
            }
        });
        await Part("you", async () =>
        {
            Push(() => new ProfileView()); await Task.Delay(4000); await Walk("profile", 6);
            if (Under<Button>(view!).FirstOrDefault(b => b.Flyout is not null) is { } g) { g.StartBringIntoView(); await Task.Delay(700); g.Flyout.ShowAt(g); await Task.Delay(700); await Look_("goal box"); g.Flyout.Hide(); }
            await Clean(); foreach (var p in new[] { "profile", "look", "order", "general", "tell", "cloud", "updates", "about" }) { Settings(p); await Task.Delay(3000); await Walk("settings " + p, 4); await Clean(); } Notices(); await Task.Delay(3000); await Walk("notifications", 6); await Clean();
            foreach (var again in new[] { "", " again" }) { OnProfile(ProfileButton, new()); await Task.Delay(900); await Look_("your menu" + again); if (VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot).SelectMany(p => Under<FlyoutPresenter>(p.Child).Append(p.Child as FlyoutPresenter)).FirstOrDefault(p => p is not null) is { Background: null or SolidColorBrush { Color.A: < 255 } }) Note("see-through", "menu" + again, "the menu under your picture has no ground" + again); await Clean(); }
            foreach (var round in new[] { true, false }) { Push(() => new PickView(round)); await Task.Delay(3500); await Walk("pick " + (round ? "a face" : "a banner"), 1); if (Under<ItemsRepeater>(view!).SelectMany(r => r.ItemsSource as IEnumerable<Tile> ?? []).FirstOrDefault() is { } t && Under<Button>(view!).FirstOrDefault(b => b.DataContext == t) is { } on) { Press(on); for (var i = 0; i < 40 && Under<TextBlock>(view!).Any(x => x.Text == "Getting its pictures"); i++) await Task.Delay(1000); await Task.Delay(2500); await Walk("pick from a title", 1); } await Clean(); }
            Go("movie"); await Task.Delay(4000); await Save(await Shoot(), "to cut"); var file = Directory.GetFiles(folder, "*to cut*").First(); foreach (var round in new[] { true, false }) { await Crop.Open(file, round); await Task.Delay(1800); await Look_("cut " + (round ? "a face" : "a banner")); Shut(); await Task.Delay(400); }
            Accounts(); await Task.Delay(3000); await Walk("accounts", 4);
            foreach (var r in Under<AccountRow>(view!).ToList()) { r.Expand(); r.StartBringIntoView(new() { VerticalAlignmentRatio = 0.2, AnimationDesired = false }); await Task.Delay(500); await Look_("account " + (Under<TextBlock>(r).FirstOrDefault()?.Text ?? "")); }
            await Clean();
        });
        await Part("sites", async () => { Sites(); await Task.Delay(4000); await Walk("sites", 4); foreach (var kind in new[] { "films", "watch" }) await Engine.Post("outbox", new Ask { Op = "file", Kind = kind }); await ((IScreen)view!).Fresh(); await Task.Delay(1000); await Walk("sites with files", 3); await Clean(); });
        await Part("boxes", async () =>
        {
            Go("home"); await Task.Delay(2500);
            void Hide() { foreach (var p in VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot)) foreach (var d in Under<ContentDialog>(p.Child).Prepend(p.Child as ContentDialog)) d?.Hide(); }
            News(new UpdateData { Now = "9.9.9", News = ["- Something is better now, and this line is long enough to need a second one in a box of this width.", "- Another thing."] }); await Task.Delay(1200); await Look_("dialog news"); Hide(); await Task.Delay(700);
            _ = Sure("Take it out of your library?", "It stays on your other sites. You can add it again at any time.", "Take it out"); await Task.Delay(1200); await Look_("dialog question"); Hide(); await Task.Delay(700);
            var m = Look.Menu(new Tile { Title = "Something", Kind = "movie", Key = "tmdb-movie-1" }); m.ShowAt(Root, new Point(300, 200)); await Task.Delay(700); await Look_("menu"); m.Hide(); await Task.Delay(400);
            var tip = new ToolTip { Content = "You and your settings" }; ToolTipService.SetToolTip(Drag, tip); tip.IsOpen = true; await Task.Delay(600); await Look_("tooltip"); tip.IsOpen = false; ToolTipService.SetToolTip(Drag, null);
        });
        await Part("viewer", async () =>
        {
            var all = Enumerable.Range(1, 3).Select(n => new Tile { Title = "Picture " + n, Poster = "https://image.tmdb.org/t/p/w500/x.jpg", Url = "https://image.tmdb.org/t/p/w500/x.jpg" }).ToList();
            Viewer.Open(all, all[1], "Pictures"); await Task.Delay(1500); await Look_("viewer"); Shut(); await Task.Delay(400);
        });
        await Part("welcome", async () =>
        {
            await Clean(); Bar.Visibility = Visibility.Collapsed; Host.Children.Clear(); Put(new WelcomeView(), () => new WelcomeView()); await Task.Delay(6000); await Look_("welcome 1");
            foreach (var n in new[] { "welcome 2", "welcome 3" }) { if (Under<Button>(view!).FirstOrDefault(b => b.Content is string s && s is "Begin" or "Continue" or "Next" or "Start" || Equals(b.Style, Look.Of("Act"))) is { } go) Press(go); await Task.Delay(6000); await Walk(n, 2); }
            Bar.Visibility = Visibility.Visible;
        });
        var text = new StringBuilder().AppendLine($"{looked} pictures, {kindsSeen.Count} kinds of control: {string.Join(", ", kindsSeen.Order())}");
        foreach (var g in faults.OrderBy(f => f.Key)) text.AppendLine($"{g.Value.N,4}x {g.Value.Line}");
        await File.WriteAllTextAsync(Path.Combine(folder, "report.txt"), text.ToString());
        if (only?.Contains("smoke") == true) await Leave(); TerminateProcess(GetCurrentProcess(), 0);
    }

    static IEnumerable<T> Under<T>(DependencyObject? at) where T : DependencyObject
    {
        if (at is null) yield break;
        for (var i = 0; i < VisualTreeHelper.GetChildrenCount(at); i++) { var c = VisualTreeHelper.GetChild(at, i); if (c is T t) yield return t; foreach (var d in Under<T>(c)) yield return d; }
    }
    void Note(string what, string key, string line) { var k = what + "|" + key; faults[k] = faults.TryGetValue(k, out var was) ? (was.N + 1, was.Line) : (1, $"{what}: {line}"); }

    /// A screen from top to bottom.
    async Task Walk(string name, int steps)
    {
        await Look_(name);
        var s = Under<ScrollViewer>(view).FirstOrDefault(v => v.ScrollableHeight > 20 && v.ActualHeight > 300);
        for (var i = 1; i < steps && s is not null && s.VerticalOffset < s.ScrollableHeight - 5; i++) { s.ChangeView(null, s.VerticalOffset + s.ViewportHeight * 0.82, null, true); await Task.Delay(1500); await Look_($"{name} {i + 1}"); }
    }

    /// Every row and every cover on the screen must be the one the data has at that place, or something old was left standing.
    void Stale(string name, List<DependencyObject> parts)
    {
        foreach (var r in parts.OfType<ItemsRepeater>())
            for (var i = 0; i < VisualTreeHelper.GetChildrenCount(r); i++)
            {
                if (VisualTreeHelper.GetChild(r, i) is not FrameworkElement { ActualHeight: > 1 } c || r.GetElementIndex(c) is var at && at < 0) continue;
                if (r.ItemsSource is IEnumerable<Row> rows) { var want = rows.ElementAtOrDefault(at)?.Title; var is_ = Under<TextBlock>(c).FirstOrDefault()?.Text; if (!string.IsNullOrEmpty(want) && is_ != want) Note("wrong", "row" + name + at, $"{name}: row {at} should be \u201C{want}\u201D and shows \u201C{is_}\u201D"); }
                else if (r.ItemsSource is IEnumerable<Tile> tiles && c is Button b && tiles.ElementAtOrDefault(at)?.Title is { Length: > 0 } title && Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(b) is { Length: > 0 } says && says != title) Note("wrong", "tile" + name + at, $"{name}: place {at} should be {title} and shows {says}");
            }
    }
    /// In the light theme no part of the bar at the top may be dark, whatever picture lies behind it.
    void TopOf(string name, Pic p) { if (Prefs.Light && over is null && Bar.Visibility == Visibility.Visible) for (var x = 4.0; x < Root.ActualWidth - 30; x += 24) if (Read(p, new(x, 2, 20, 5)) is { } top && Lum(top.Ground) < 0.45) { Note("broke", "bar" + name, $"{name}: the bar is dark, {Hex(top.Ground)} at {x:0}"); break; } }

    async Task Look_(string name)
    {
        looked++; var pops = VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot).Where(p => p.Child is FrameworkElement { ActualWidth: > 20 }).ToList();
        if (pops.Count > 0) { await Pop(name, pops); return; }
        UIElement stage = over is not null ? Above : Root; var parts = All(stage).ToList();
        var ctl = parts.OfType<Control>().Where(c => Moves(c) && In(c, stage)).ToList();
        foreach (var c in ctl) kindsSeen.Add(c.GetType().Name);
        foreach (var t in parts.OfType<TextBlock>().Where(t => t.ActualHeight > 0 && (t.Text.Contains("could not be read") || t.Text.Contains("did not answer")))) Note("broke", name + t.Text, $"{name}: \"{t.Text}\"");
        var rest = await Shoot(); await Save(rest, name); Words_(name, parts, stage, rest);
        TopOf(name, rest); Stale(name, parts);
        foreach (var state in new[] { "PointerOver", "Pressed", "Focused" })
        {
            var mine = ctl.Where(c => Has(c, state)).ToList(); if (mine.Count == 0) continue;
            foreach (var c in mine) To(c, state);
            await Task.Delay(420); var now = await Shoot(); await Save(now, $"{name} - {state}");
            foreach (var c in mine) Compare(name, c, state, rest, now, Box(c, stage));
            foreach (var c in mine) To(c, null);
        }
        await Task.Delay(420); var end = await Shoot();
        foreach (var c in ctl.Where(c => c is not (TextBox or PasswordBox))) if (Far(rest, end, Box(c, stage)) is > 1.5 and < 90) Note("stays lit", Who(c), $"{Who(c)} after the mouse has left ({name})");
    }
    static bool Moves(Control c) => c is ButtonBase or ToggleSwitch or ComboBox or TextBox or PasswordBox or MenuFlyoutItemBase or ComboBoxItem && c is not (RepeatButton or MenuFlyoutSeparator) && c.IsEnabled && !ReferenceEquals(c.Style, Look.Of("TileButton"));
    static bool Has(Control c, string state) => c is TextBox or PasswordBox ? state != "Pressed" : state != "Focused" || c is ComboBox;
    static void To(Control c, string? state)
    {
        if (state is null && c is TextBox or PasswordBox or ComboBox) VisualStateManager.GoToState(c, c.FocusState == FocusState.Unfocused ? "Unfocused" : "Focused", false);
        VisualStateManager.GoToState(c, state ?? "Normal", false);
        if (c is ToggleButton { IsChecked: true } and not RadioButton) VisualStateManager.GoToState(c, "Checked" + state, false);
        if (c is ComboBoxItem { IsSelected: true }) VisualStateManager.GoToState(c, "Selected" + state, false);
    }
    void Compare(string name, Control c, string state, Pic rest, Pic now, Rect r)
    {
                var (a, b) = (Read(rest, r), Read(now, r)); if (a is null || b is null) return; var who = Who(c);
                if (b.Value.Ink < 3 && a.Value.Ink >= 2) Note("cannot be read", who + state, $"{who}, {state}: text contrast {a.Value.Ink:0.0} becomes {b.Value.Ink:0.0} on {Hex(b.Value.Ground)} ({name})");
                else if (state != "Focused" && Far(rest, now, r) < 1.2) Note("does not react", who + state, $"{who}, {state} ({name})");
                if (Math.Abs(Lum(a.Value.Ground) - Lum(b.Value.Ground)) > 0.45) Note("jumps", who + state, $"{who}, {state}: {Hex(a.Value.Ground)} turns into {Hex(b.Value.Ground)} ({name})");
                if (Blue(now, r) > 0.01 && Blue(rest, r) <= 0.01) Note("Windows blue", who + state, $"{who}, {state} ({name})");
    }
    /// Menus, lists that drop down, dialogs and hints are windows of their own: every piece is drawn by itself, on the ground these have.
    async Task Pop(string name, List<Popup> pops)
    {
        foreach (var p in pops) await Save(await Alone((FrameworkElement)p.Child), name + (p == pops[0] ? "" : " b"));
        var parts = pops.SelectMany(p => All(p.Child)).ToList(); var ctl = parts.OfType<Control>().Where(c => Moves(c) && c.ActualWidth > 4 && Seen_(c) > 0.12).ToList(); var rest = new Dictionary<Control, Pic>();
        foreach (var c in ctl) { kindsSeen.Add(c.GetType().Name); rest[c] = await Alone(c); }
        foreach (var t in parts.OfType<TextBlock>().Where(t => !string.IsNullOrWhiteSpace(t.Text) && t.ActualWidth > 2 && Seen_(t) > 0.12 && Up<Control>(t)?.IsEnabled != false))
        {
            var says = t.Text.Length > 34 ? t.Text[..34] : t.Text; if (t.IsTextTrimmed) Note("cut short", name + says, $"\"{says}\" ({name})");
            if (Up<ButtonBase>(t) is null && await Alone(t) is { } x && Read(x, new(0, 0, t.ActualWidth, t.ActualHeight)) is { } y && y.Ink < 4.5) Note("faint words", name + says, $"\"{says}\" {t.FontSize:0.#}px, contrast {y.Ink:0.0} on {Hex(y.Ground)} ({name})");
        }
        foreach (var state in new[] { "PointerOver", "Pressed", "Focused" })
        {
            var mine = ctl.Where(c => Has(c, state)).ToList(); if (mine.Count == 0) continue; foreach (var c in mine) To(c, state); await Task.Delay(420);
            await Save(await Alone((FrameworkElement)pops[0].Child), $"{name} - {state}"); foreach (var c in mine) Compare(name, c, state, rest[c], await Alone(c), new(0, 0, c.ActualWidth, c.ActualHeight)); foreach (var c in mine) To(c, null);
        }
    }
    static async Task<Pic> Alone(FrameworkElement e, bool bare = false)
    {
        var t = new RenderTargetBitmap(); await t.RenderAsync(e); if (t.PixelWidth == 0 && e is ContentControl { Content: FrameworkElement inner }) await t.RenderAsync(inner); var px = (await t.GetPixelsAsync()).ToArray(); byte[] ground = Prefs.Light ? [255, 255, 255] : [0x22, 0x1C, 0x1C];
        if (!bare) for (var i = 0; i + 3 < px.Length; i += 4) { var a = 255 - px[i + 3]; for (var c = 0; c < 3; c++) px[i + c] = (byte)Math.Min(255, px[i + c] + ground[c] * a / 255); px[i + 3] = 255; }
        return new(px, t.PixelWidth, t.PixelHeight, e.XamlRoot.RasterizationScale);
    }

    /// Words in their normal state: readable, whole, inside what holds them, not on top of other words.
    void Words_(string name, List<DependencyObject> parts, UIElement stage, Pic pic)
    {
        var words = parts.OfType<TextBlock>().Where(t => !string.IsNullOrWhiteSpace(t.Text) && t.ActualWidth > 2 && In(t, stage) && Seen_(t) > 0.12 && Up<Control>(t)?.IsEnabled != false && t.FontSize != 54 && !(Up<Hero>(t) is not null && Up<ScrollViewer>(t) is { VerticalOffset: > 0 })).ToList();      // initials under a missing face are only decoration, and the banner fades as it leaves
        foreach (var t in words)
        {
            var r = Box(t, stage); var tile = Up<Button>(t) is { } b && ReferenceEquals(b.Style, Look.Of("TileButton")); var says = t.Text.Length > 34 ? t.Text[..34] : t.Text; var big = t.FontSize >= 22 || t.Text is [> '\uE000' and < '\uF8FF'];
            if (!tile || t.Opacity > 0.2) if (Read(pic, r) is { } x && x.Ink < (big ? 3 : 4.5)) Note("faint words", name + says, $"\"{says}\" {t.FontSize:0.#}px, contrast {x.Ink:0.0} on {Hex(x.Ground)} ({name})");
            if (t.IsTextTrimmed && !tile) Note("cut short", name + says, $"\"{says}\" ({name})");
            if (Up<ButtonBase>(t) is { } h && !tile) { var o = Box(h, stage); if (r.Left < o.Left - 1 || r.Right > o.Right + 1 || r.Top < o.Top - 1 || r.Bottom > o.Bottom + 1) Note("sticks out", name + says, $"\"{says}\" of its button ({name})"); }
            if (r.Right > ((FrameworkElement)stage).ActualWidth + 1 && Across(t) is null) Note("leaves the window", name + says, $"\"{says}\" ({name})");
        }
        var free = words.Where(t => !(Up<Button>(t) is { } b && ReferenceEquals(b.Style, Look.Of("TileButton")))).Select(t => (t, r: Box(t, stage))).ToList();
        for (var i = 0; i < free.Count; i++) for (var j = i + 1; j < free.Count; j++)
        {
            var (a, b) = (free[i].r, free[j].r); var w = Math.Min(a.Right, b.Right) - Math.Max(a.Left, b.Left); var h = Math.Min(a.Bottom, b.Bottom) - Math.Max(a.Top, b.Top);
            if (w > 4 && h > 6 && !Inside(free[i].t, Bar) && !Inside(free[j].t, Bar)) Note("words on words", name + free[i].t.Text + free[j].t.Text, $"\"{free[i].t.Text}\" and \"{free[j].t.Text}\" by {w:0}x{h:0} ({name})");
        }
        foreach (var c in parts.OfType<Control>().Where(c => c is ToggleSwitch or ProgressBar or RadioButton or CheckBox or Slider && In(c, stage) && !ReferenceEquals(c.Style, Look.Of("Swatch")))) if (Blue(pic, Box(c, stage)) > 0.01) Note("Windows blue", Who(c), $"{Who(c)}, at rest ({name})");
    }

    static IEnumerable<DependencyObject> All(DependencyObject at) { if (at is UIElement { Visibility: Visibility.Collapsed }) yield break; yield return at; for (var i = 0; i < VisualTreeHelper.GetChildrenCount(at); i++) foreach (var d in All(VisualTreeHelper.GetChild(at, i))) yield return d; }
    static T? Up<T>(DependencyObject at) where T : DependencyObject { for (var p = VisualTreeHelper.GetParent(at); p is not null; p = VisualTreeHelper.GetParent(p)) if (p is T t) return t; return null; }
    static ScrollViewer? Across(DependencyObject at) { for (var p = Up<ScrollViewer>(at); p is not null; p = Up<ScrollViewer>(p)) if (p.HorizontalScrollMode != ScrollMode.Disabled) return p; return null; }
    static double Seen_(UIElement e) { var o = e.Opacity; for (var p = VisualTreeHelper.GetParent(e); p is not null; p = VisualTreeHelper.GetParent(p)) if (p is UIElement u) { if (u.Visibility == Visibility.Collapsed) return 0; o *= u.Opacity; } return o; }
    /// A text that is centred or set to the right says only how wide its letters are, not where they stand in the room it has.
    static Rect Box(FrameworkElement e, UIElement stage) => e.TransformToVisual(stage).TransformBounds(new(0, 0, e is TextBlock { TextAlignment: not TextAlignment.Left } ? Math.Max(e.ActualWidth, LayoutInformation.GetLayoutSlot(e).Width - e.Margin.Left - e.Margin.Right) : e.ActualWidth, e.ActualHeight));
    /// Wholly on screen, and not under the bar at the top or scrolled out of its row.
    bool In(FrameworkElement e, UIElement stage)
    {
        if (e.ActualWidth < 4 || Seen_(e) < 0.12) return false; var r = Box(e, stage); var s = (FrameworkElement)stage;
        if (r.Left < 0 || r.Top < 0 || r.Right > s.ActualWidth + 40 || r.Bottom > s.ActualHeight) return false;
        if (ReferenceEquals(stage, Root) && !Inside(e, Bar) && !Inside(e, Toast) && (r.Top < 52 || Toast.Visibility == Visibility.Visible && r.Bottom > Root.ActualHeight - 90)) return false;
        for (var p = Up<ScrollViewer>(e); p is not null; p = Up<ScrollViewer>(p)) { var v = Box(p, stage); if (r.Left < v.Left - 1 || r.Right > v.Right + 1 || r.Top < v.Top - 1 || r.Bottom > v.Bottom + 1) return false; }
        return true;
    }
    static string Who(Control c)
    {
        var style = new[] { "Act", "Small", "Link", "Icon", "Tab", "Pill", "Field", "Side", "Swatch", "Item" }.FirstOrDefault(s => ReferenceEquals(c.Style, Look.Of(s)));
        var says = c switch { ContentControl { Content: string s } => s, ToggleSwitch t => t.OnContent as string ?? "", TextBox b => b.PlaceholderText, MenuFlyoutItem m => m.Text, _ => "" }; if (says is [> '\uE000' and < '\uF8FF']) says = Microsoft.UI.Xaml.Automation.AutomationProperties.GetName(c);
        return $"{c.GetType().Name} {style} \"{(says.Length > 30 ? says[..30] : says)}\"";
    }

    /* ------------------------------------------------ pixels */
    static double Lum((byte R, byte G, byte B) c) { static double L(byte v) { var x = v / 255.0; return x <= 0.03928 ? x / 12.92 : Math.Pow((x + 0.055) / 1.055, 2.4); } return 0.2126 * L(c.R) + 0.7152 * L(c.G) + 0.0722 * L(c.B); }
    static string Hex((byte R, byte G, byte B) c) => $"#{c.R:X2}{c.G:X2}{c.B:X2}";
    static (int X0, int Y0, int X1, int Y1) Cut(Pic p, Rect r) => (Math.Max(0, (int)(r.Left * p.Scale) + 1), Math.Max(0, (int)(r.Top * p.Scale) + 1), Math.Min(p.W, (int)(r.Right * p.Scale) - 1), Math.Min(p.H, (int)(r.Bottom * p.Scale) - 1));
    /// The colour most of it has, and how well the strongest part of the writing stands out from that.
    static (double Ink, (byte R, byte G, byte B) Ground)? Read(Pic p, Rect r)
    {
        var (x0, y0, x1, y1) = Cut(p, r); if (x1 - x0 < 4 || y1 - y0 < 4) return null; var bins = new Dictionary<int, (int N, int R, int G, int B)>();
        for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) { var i = (y * p.W + x) * 4; int b = p.Px[i], g = p.Px[i + 1], d = p.Px[i + 2]; var k = d >> 4 << 8 | g >> 4 << 4 | b >> 4; var v = bins.GetValueOrDefault(k); bins[k] = (v.N + 1, v.R + d, v.G + g, v.B + b); }
        var most = bins.Values.MaxBy(v => v.N); (byte, byte, byte) ground = ((byte)(most.R / most.N), (byte)(most.G / most.N), (byte)(most.B / most.N)); var l = Lum(ground);
        var need = Math.Clamp((x1 - x0) * (y1 - y0) / 250, 4, 10); var got = 0; foreach (var (c, n) in bins.Values.Select(v => (c: Ratio(l, Lum(((byte)(v.R / v.N), (byte)(v.G / v.N), (byte)(v.B / v.N)))), v.N)).OrderByDescending(v => v.c)) { got += n; if (got >= need) return (c, ground); }
        return (1, ground);
    }
    static double Ratio(double a, double b) => (Math.Max(a, b) + 0.05) / (Math.Min(a, b) + 0.05);
    static double Far(Pic a, Pic b, Rect r) { var (x0, y0, x1, y1) = Cut(a, r); double sum = 0; var n = 0; for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) { var i = (y * a.W + x) * 4; if (i + 2 >= b.Px.Length) continue; sum += Math.Abs(a.Px[i] - b.Px[i]) + Math.Abs(a.Px[i + 1] - b.Px[i + 1]) + Math.Abs(a.Px[i + 2] - b.Px[i + 2]); n++; } return n == 0 ? 99 : sum / n / 3; }
    static double Blue(Pic p, Rect r) { var (x0, y0, x1, y1) = Cut(p, r); int n = 0, all = 0; for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) { var i = (y * p.W + x) * 4; int b = p.Px[i], g = p.Px[i + 1], d = p.Px[i + 2]; all++; if (b > 150 && b - d > 90 && g > 90) n++; } return all == 0 ? 0 : (double)n / all; }

    /// With the PC locked and its screen off, Windows goes on handing out the last picture it made. The desktop that takes the keys is not ours then.
    static bool Locked() { var d = OpenInputDesktop(0, false, 1); if (d == 0) return true; CloseDesktop(d); return false; }
    async Task<Pic> Shoot()
    {
        if (Environment.GetEnvironmentVariable("EH_AUDIT_DRAW") is not null || Locked()) return await Drawn();
        var scale = Root.XamlRoot.RasterizationScale;
        var h = WinRT.Interop.WindowNative.GetWindowHandle(this); GetWindowRect(h, out var o); var at = new P(); ClientToScreen(h, ref at); int w = o.Right - o.Left, e = o.Bottom - o.Top, dx = at.X - o.Left, dy = at.Y - o.Top;
        var all = await Task.Run(() =>
        {
            var info = new Info { Size = 40, W = w, H = -e, Planes = 1, Bits = 32 }; var dc = CreateCompatibleDC(0); var bmp = CreateDIBSection(dc, ref info, 0, out var bits, 0, 0); var was = SelectObject(dc, bmp); PrintWindow(h, dc, 2);
            var b = new byte[w * e * 4]; Marshal.Copy(bits, b, 0, b.Length); SelectObject(dc, was); DeleteObject(bmp); DeleteDC(dc); return b;
        });
        int cw = (int)Math.Round(Root.ActualWidth * scale), ch = (int)Math.Round(Root.ActualHeight * scale); var cut = new byte[cw * ch * 4];
        for (var y = 0; y < ch && y + dy < e; y++) Array.Copy(all, ((y + dy) * w + dx) * 4, cut, y * cw * 4, Math.Min(cw, w - dx) * 4); for (var i = 3; i < cut.Length; i += 4) cut[i] = 255;
        var seen = new Pic(cut, cw, ch, scale); return Empty(seen) ? await Drawn() : seen;
    }
    /// Nothing but one colour below the bar: with the PC locked and its screen off, or on a machine without one, Windows hands out a picture with only the three window buttons in it.
    static bool Empty(Pic p) { var o = (int)(48 * p.Scale) * p.W * 4; for (var i = o + 4; i + 2 < p.Px.Length; i += 4) if (Math.Abs(p.Px[i] - p.Px[o]) + Math.Abs(p.Px[i + 1] - p.Px[o + 1]) + Math.Abs(p.Px[i + 2] - p.Px[o + 2]) > 12) return false; return true; }
    /// Then the window draws itself, with whatever is open on top. Blurs and shadows are missing, words, pictures and places are right.
    async Task<Pic> Drawn()
    {
        var glass = Shade.Background; if (glass == frost) Shade.Background = new SolidColorBrush(frost.TintColor);        // frosted glass is made by the screen, so here it is plain
        var all = await Alone(Root); Shade.Background = glass; var scale = all.Scale;
        foreach (var p in VisualTreeHelper.GetOpenPopupsForXamlRoot(Root.XamlRoot).Reverse()) if (p.Child is FrameworkElement { ActualWidth: > 1 } c)
        {
            var at = c.TransformToVisual(Root).TransformPoint(new()); var one = await Alone(c, true); int x0 = (int)Math.Round(at.X * scale), y0 = (int)Math.Round(at.Y * scale);
            for (var y = Math.Max(0, -y0); y < one.H && y + y0 < all.H; y++) for (var x = Math.Max(0, -x0); x < one.W && x + x0 < all.W; x++)
            {
                int i = (y * one.W + x) * 4, o = ((y + y0) * all.W + x + x0) * 4, a = 255 - one.Px[i + 3]; for (var k = 0; k < 3; k++) all.Px[o + k] = (byte)Math.Min(255, one.Px[i + k] + all.Px[o + k] * a / 255);
            }
        }
        return all;
    }
    async Task Save(Pic p, string name)
    {
        if (p.W == 0 || p.H == 0) return;
        using var s = new Windows.Storage.Streams.InMemoryRandomAccessStream(); var enc = await BitmapEncoder.CreateAsync(BitmapEncoder.JpegEncoderId, s);
        enc.SetPixelData(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Ignore, (uint)p.W, (uint)p.H, 96, 96, p.Px); await enc.FlushAsync(); s.Seek(0); var b = new byte[s.Size]; await s.ReadAsync(b.AsBuffer(), (uint)s.Size, Windows.Storage.Streams.InputStreamOptions.None);
        await File.WriteAllBytesAsync(Path.Combine(folder, $"{looked:000} {string.Concat(name.Select(c => char.IsLetterOrDigit(c) || c is ' ' or '-' ? c : '_'))}.jpg"), b);
    }
    struct P { public int X, Y; } struct Edge { public int Left, Top, Right, Bottom; } struct Info { public int Size, W, H; public short Planes, Bits; public int Kind, Bytes, Px, Py, Used, Main; }
    [DllImport("user32.dll")] static extern bool GetWindowRect(nint h, out Edge r); [DllImport("user32.dll")] static extern bool ClientToScreen(nint h, ref P p); [DllImport("user32.dll")] static extern nint OpenInputDesktop(uint flags, bool inherit, uint access); [DllImport("user32.dll")] static extern bool CloseDesktop(nint d); [DllImport("user32.dll")] static extern bool PrintWindow(nint h, nint dc, uint how);
    [DllImport("gdi32.dll")] static extern nint CreateCompatibleDC(nint dc); [DllImport("gdi32.dll")] static extern nint CreateDIBSection(nint dc, ref Info i, uint use, out nint bits, nint s, uint o); [DllImport("gdi32.dll")] static extern nint SelectObject(nint dc, nint o); [DllImport("gdi32.dll")] static extern bool DeleteObject(nint o); [DllImport("gdi32.dll")] static extern bool DeleteDC(nint dc);
}
#endif
