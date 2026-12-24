using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.System;
using Windows.UI;

namespace Otium;

/// How you like it. The parts stand at the left, one of them is open; a choice shows at once and is kept without a button to save it.
public sealed partial class SettingsView : UserControl, IScreen
{
    static readonly (string Key, string Label, string Sign)[] Parts = [("profile", "Profile", "\uE77B"), ("look", "Appearance", "\uE790"), ("order", "Sections and Home", "\uE8FD"), ("general", "General", "\uE713"), ("tell", "Notifications", "\uEA8F"), ("accounts", "Accounts", "\uE71B"), ("cloud", "Online sync", "\uE753"), ("updates", "Updates", "\uE895"), ("about", "Your data and about", "\uE946")];
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly Grid root = new() { Background = new SolidColorBrush(Prefs.Room) }; readonly StackPanel side = new() { Spacing = 3 }, page = new() { Spacing = 40, HorizontalAlignment = HorizontalAlignment.Left }; readonly ScrollViewer strip;
    readonly TextBlock title = new() { Text = "Settings", FontFamily = Look.Poster, FontSize = 54, Margin = new(56, 62, 0, 0), VerticalAlignment = VerticalAlignment.Top, HorizontalAlignment = HorizontalAlignment.Left };
    readonly ProfileHead head = new(true); string open = ""; bool narrow, asleep; double wasAt;
    public static string At = "profile";                 // the part that is open, should the screen have to be made anew
    public Color Ground => Prefs.Room;
    public double Down => narrow ? 0 : scroll.VerticalOffset;
    public event Action? Moved;

    public SettingsView(string part)
    {
        foreach (var (k, l, g) in Parts)
        {
            if (k == "cloud" && !MainWindow.Now.State.Cloud) continue;
            var b = new RadioButton { Style = Look.Of("Side"), GroupName = "settings" + GetHashCode(), Tag = k, Content = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12, Children = { new FontIcon { Glyph = g, FontSize = 15 }, new TextBlock { Text = l } } } };
            AutomationProperties.SetName(b, l); b.Checked += (_, _) => Show(k); side.Children.Add(b);
        }
        strip = Look.Across(side); scroll.Content = page; root.Children.Add(scroll); root.Children.Add(title); root.Children.Add(strip); Content = root;
        scroll.ViewChanged += (_, _) => Moved?.Invoke(); SizeChanged += (_, e) => Fit(e.NewSize.Width); Loaded += (_, _) => { Cloud.Told -= Drawn; Cloud.Told += Drawn; }; Unloaded += (_, _) => { look.Stop(); Cloud.Told -= Drawn; }; look.Tick += async (_, _) => { if (await Updates.Read() is { } u) Draw(u); };
        page.ChildrenTransitions = null; Fit(1400); Open(part);
    }
    public void Open(string part) { foreach (RadioButton b in side.Children) if ((string)b.Tag == part) b.IsChecked = true; }
    /// The parts stand beside the page, or in a row above it when the window is small.
    void Fit(double w)
    {
        narrow = w < 1060; side.Orientation = narrow ? Orientation.Horizontal : Orientation.Vertical; foreach (RadioButton b in side.Children) ((StackPanel)b.Content).Children[0].Visibility = narrow ? Visibility.Collapsed : Visibility.Visible;
        strip.Width = narrow ? double.NaN : 232; strip.HorizontalAlignment = narrow ? HorizontalAlignment.Stretch : HorizontalAlignment.Left; strip.VerticalAlignment = VerticalAlignment.Top; strip.Margin = narrow ? new(42, 132, 0, 0) : new(42, 142, 0, 0);
        scroll.Margin = narrow ? new(0, 180, 0, 0) : new(0); page.Margin = narrow ? new(56, 14, 56, 60) : new(336, 150, 56, 60); page.Width = Math.Clamp(w - (narrow ? 112 : 392), 300, 860);
    }

    /* ------------------------------------------------ pieces every part is made of */
    static TextBlock Soft(string t) => new() { Text = t, Style = Look.Of("Soft"), FontSize = 13.5 };
    static StackPanel Group(string? name, params UIElement[] lines)
    {
        var p = new StackPanel(); if (name is not null) p.Children.Add(new TextBlock { Text = name, Style = Look.Of("Head"), Margin = new(0, 0, 0, 6) });
        for (var i = 0; i < lines.Length; i++) { if (i > 0) p.Children.Add(new Border { Height = 1, Background = Look.Ink(0x16) }); p.Children.Add(lines[i]); } return p;
    }
    /// What it is at the left, the choice at the right; a wide choice goes under the words.
    static FrameworkElement Line(string name, string? about, FrameworkElement? choice, bool under = false)
    {
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Spacing = 2, Children = { new TextBlock { Text = name, FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap } } }; if (about is not null) words.Children.Add(Soft(about));
        if (choice is not null && AutomationProperties.GetName(choice) == "") AutomationProperties.SetName(choice, choice is Button { Content: string says } && !name.StartsWith(says) ? $"{says}, {name}" : name);     // what is written on a button comes first: voice control goes by it
        if (under) { var s = new StackPanel { Spacing = 14, Padding = new(0, 16, 0, 18), Children = { words } }; if (choice is not null) s.Children.Add(choice); return s; }
        var g = new Grid { ColumnSpacing = 28, MinHeight = 68, Padding = new(0, 12, 0, 12) }; g.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); g.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); g.Children.Add(words);
        if (choice is not null) { choice.VerticalAlignment = VerticalAlignment.Center; Grid.SetColumn(choice, 1); g.Children.Add(choice); } return g;
    }
    static ToggleSwitch Switch(bool on, Action<bool> to) { var t = new ToggleSwitch { IsOn = on, OnContent = null, OffContent = null, MinWidth = 0, Margin = new(0, 0, -12, 0) }; t.Toggled += (_, _) => to(t.IsOn); return t; }
    static int groups;
    static StackPanel Pills(string now, Action<string> to, params (string Value, string Label)[] all)
    {
        var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6 }; var g = "pick" + groups++;
        foreach (var (v, l) in all) { var b = new RadioButton { Content = l, Style = Look.Of("Pill"), GroupName = g, IsChecked = v == now }; b.Click += (_, _) => to(v); p.Children.Add(b); } return p;
    }

    void Show(string part)
    {
        if (open == part) return; open = At = part; look.Stop(); page.Children.Clear(); scroll.ChangeView(null, 0, null, true); foreach (var e in part switch { "look" => Appearance(), "order" => Order(), "general" => General(), "tell" => Told(), "accounts" => Accounts(), "cloud" => Online(), "updates" => News(), "about" => About(), _ => Profile() }) page.Children.Add(e);
        if (IsLoaded) Motion.Enter(page, 0, 14, 0, 300);
    }

    /* ------------------------------------------------ profile */
    IEnumerable<UIElement> Profile()
    {
        Button Menu(string text, bool round) { var b = Look.Button(text, "Small", () => { }); b.Click += (_, _) => Portrait.Menu(round).ShowAt(b, new Microsoft.UI.Xaml.Controls.Primitives.FlyoutShowOptions { Placement = Microsoft.UI.Xaml.Controls.Primitives.FlyoutPlacementMode.BottomEdgeAlignedLeft }); return b; }
        TextBox Box(string text, string hint, int most, double width, Func<string> was, Func<string, Ask> ask)
        {
            var b = new TextBox { Text = text, PlaceholderText = hint, MaxLength = most, Width = width, Style = Look.Of("Field") };
            async void Save() { var t = b.Text.Trim(); if (t == was()) return; await Engine.Post("profile", ask(t)); await MainWindow.Now.Refresh(); await Card(); MainWindow.Now.Changed(this); }
            b.LostFocus += (_, _) => Save(); b.KeyDown += (_, e) => { if (e.Key == VirtualKey.Enter) Save(); }; return b;
        }
        var s = MainWindow.Now.State; _ = Card();
        yield return head;
        yield return Group(null,
            Line("Picture", "From this PC, or a face, cover or scene from your library.", Menu("Change", true)), Line("Banner", "The wide picture behind your name. Left alone, it is a scene from one of your favourites and changes every day.", Menu("Change", false)),
            Line("Name", null, Box(s.Name, "Your name", 40, 340, () => MainWindow.Now.State.Name, t => new Ask { Name = t })), Line("A line about you", null, Box(s.Bio, "What you are into just now", 120, 340, () => MainWindow.Now.State.Bio, t => new Ask { Bio = t })));
    }
    async Task Card() { if (await Engine.Get("profile", Wire.Default.ProfileData) is { Error: null } d) await head.Show(d); }

    /* ------------------------------------------------ appearance */
    IEnumerable<UIElement> Appearance()
    {
        var dots = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 }; var g = "accent" + groups++;
        RadioButton Dot(string value, string name, Brush fill, string? sign = null)
        {
            var b = new RadioButton { Style = Look.Of("Swatch"), GroupName = g, Background = fill, IsChecked = Prefs.Now.Accent.Equals(value, StringComparison.OrdinalIgnoreCase), Content = sign }; AutomationProperties.SetName(b, name); ToolTipService.SetToolTip(b, name);
            b.Click += (_, _) => Prefs.Set(new Ask { Accent = value }); dots.Children.Add(b); return b;
        }
        foreach (var (n, h) in Prefs.Colours) Dot(h, n, new SolidColorBrush(Prefs.On(Prefs.Read(h))));
        if (Prefs.Own(MainWindow.Now.State.Pic) is { } own) { var b = Dot("picture", "From your picture", Look.Ink(0x2E)); _ = Tone(); async Task Tone() { b.Background = new SolidColorBrush(Prefs.On(await Art.Tint(own))); b.Content = "\uE77B"; } }
        yield return Group(null,
            Line("Theme", "Pictures and the words on them stay as they are in both.", Pills(Prefs.Now.Theme, v => Prefs.Set(new Ask { Theme = v }), ("dark", "Dark"), ("light", "Light"), ("windows", "As in Windows"))),
            Line("Accent", "The colour of the logo, the section you are in, what you have chosen, progress and the main button.", dots, true),
            Line("Colour of the pages", "A page can take its colour from the big picture on it, or stay plain.", Pills(Prefs.Now.Page, v => Prefs.Set(new Ask { Page = v }), ("picture", "From the picture"), ("dark", "Always plain"))),
            Line("Movement", "Screens that slide, covers that grow and numbers that count up.", Pills(Prefs.Now.Motion, v => Prefs.Set(new Ask { Motion = v }), ("windows", "As in Windows"), ("on", "On"), ("off", "Off"))),
            Line("The big picture moves on by itself", "Every 12 seconds, while you are at the top of a page.", Switch(Prefs.Now.Turn, on => Prefs.Set(new Ask { Turn = on }))));
        yield return Group("Covers", Line("Size", "Smaller covers show more at once.", Pills(Prefs.Now.Covers, v => { Prefs.Set(new Ask { Covers = v }); Sample(); }, ("small", "Small"), ("medium", "Medium"), ("large", "Large"))), sample);
        _ = Samples();
    }
    readonly ItemsRepeater covers = new() { ItemTemplate = Look.TileT, Layout = new StackLayout { Orientation = Orientation.Horizontal, Spacing = 16 } }; readonly Grid sample = new() { Height = 330, Padding = new(0, 20, 0, 0), IsHitTestVisible = false }; List<Tile> some = [];
    async Task Samples()
    {
        if (sample.Children.Count == 0) { var s = Look.Across(covers); s.VerticalAlignment = VerticalAlignment.Top; sample.Children.Add(s); covers.ElementPrepared += Look.Ready; covers.ElementClearing += Look.Gone; }
        if (some.Count == 0) some = [.. ((await Engine.Get("profile", Wire.Default.ProfileData))?.Rows.FirstOrDefault(r => r.Shape == "tall")?.Tiles ?? []).Take(8)];
        if (some.Count == 0) some = [.. ((await Engine.Get("list?kind=movie&src=all", Wire.Default.ListData))?.Tiles ?? []).Take(8)]; Sample();
    }
    void Sample() { covers.ItemsSource = null; foreach (var t in some) { t.Shape = "tall"; t.Shown = true; } covers.ItemsSource = some.Select(t => new Tile { Id = t.Id, Key = t.Key, Kind = t.Kind, Title = t.Title, Poster = t.Poster, Wide = t.Wide, Sub = t.Sub, Shown = true }).ToList(); }

    /* ------------------------------------------------ sections, and the rows of Home */
    IEnumerable<UIElement> Order()
    {
        var s = MainWindow.Now.State; var names = MainWindow.Sections.ToDictionary(x => x.Key, x => x.Label);
        var tabs = new Sorter([.. s.Kinds.Concat(names.Keys.Where(k => !s.Kinds.Contains(k))).Select(k => new Sorter.Entry(k, names[k], s.Kinds.Contains(k)))], one: true); var home = new ContentControl { HorizontalContentAlignment = HorizontalAlignment.Stretch, IsTabStop = false }; Rows();
        tabs.Changed += async all =>
        {
            var on = all.Where(e => e.On).Select(e => e.Key).ToList(); await Engine.Post("profile", new Ask { Kinds = on }); await MainWindow.Now.Refresh(); MainWindow.Now.Worn(); Rows();
        };
        void Rows()
        {
            var on = MainWindow.Now.State.Kinds; var known = MainWindow.Now.State.Rows.Where(r => r.Kind == "" || on.Contains(r.Kind)).ToDictionary(r => r.Key); var order = Prefs.Now.Rows; var list = new Sorter([.. order.Where(known.ContainsKey).Select(k => new Sorter.Entry(k, known[k].Label, !Prefs.Now.Off.Contains(k)))]);
            list.Changed += all =>
            {
                var shown = new Queue<string>(all.Select(e => e.Key)); var next = Prefs.Now.Rows.Select(k => known.ContainsKey(k) ? shown.Dequeue() : k).ToList();       // rows of a section you do not use keep their place
                Prefs.Set(new Ask { Rows = next, Off = [.. Prefs.Now.Off.Where(k => !known.ContainsKey(k)), .. all.Where(e => !e.On).Select(e => e.Key)] });
            };
            home.Content = list;
        }
        yield return Group(null, Line("Sections", "Switch off what you never look at, and drag the rest into your order. A section that is off is gone from the top bar and from Home; nothing leaves your library.", tabs, true),
            Line("Lounge", "Shuffle picks something for you, and three small games. It stands at the end of the top bar.", Switch(Prefs.Now.Fun, async on => { await Engine.Post("look", new Ask { Fun = on }); await MainWindow.Now.Refresh(); })));
        yield return Group(null, Line("Rows on Home", "From top to bottom. A row with nothing in it is not shown.", home, true));
        yield return Look.Button("Back to the usual order", "Small", async () =>
        {
            await Engine.Post("profile", new Ask { Kinds = [.. MainWindow.Sections.Select(x => x.Key)] }); Prefs.Set(new Ask { Rows = [.. MainWindow.Now.State.Rows.Select(r => r.Key)], Off = [] }); await MainWindow.Now.Refresh(); MainWindow.Now.Worn(); open = ""; Show("order"); MainWindow.Now.Say("Everything is in its usual place");
        });
    }

    /* ------------------------------------------------ general */
    IEnumerable<UIElement> General()
    {
        var start = new ComboBox { Height = 42, CornerRadius = new(21), Padding = new(18, 0, 0, 0), FontSize = 14, MinWidth = 150, BorderThickness = new(0) }; var on = MainWindow.Now.State.Kinds;
        foreach (var (k, l) in MainWindow.Sections.Where(x => on.Contains(x.Key)).Prepend(("home", "Home")).Concat(Prefs.Now.Fun ? [("fun", "Lounge")] : [])) start.Items.Add(new ComboBoxItem { Content = l, Tag = k });
        start.SelectedIndex = Math.Max(0, start.Items.OfType<ComboBoxItem>().ToList().FindIndex(i => (string)i.Tag == Prefs.Now.Start)); start.SelectionChanged += (_, _) => { if (start.SelectedItem is ComboBoxItem { Tag: string k }) Prefs.Set(new Ask { Start = k }); };
        var there = new[] { ("steam", "Steam"), ("spotify", "Spotify"), ("com.epicgames.launcher", "Epic Games") }.Where(a => Apps.Here(a.Item1)).Select(a => a.Item2).ToList();
        yield return Group(null,
            Line("Open Otium with", null, start),
            Line("Pages of Steam, Spotify and Epic Games", there.Count > 0 ? $"On this PC: {string.Join(", ", there)}. Everything else opens in your browser." : "None of the three is on this PC, so their pages open in your browser.", Pills(Prefs.Now.Links, v => Prefs.Set(new Ask { Links = v }), ("app", "In their app"), ("web", "In the browser"))),
            Line("Hide what you have not seen yet", "The pictures and texts of episodes you have not reached stay covered.", Switch(Prefs.Now.Spoilers, x => Prefs.Set(new Ask { Spoilers = x }))));
    }

    /* ------------------------------------------------ notifications */
    readonly ContentControl talk = new() { HorizontalContentAlignment = HorizontalAlignment.Stretch, IsTabStop = false };
    IEnumerable<UIElement> Told() { _ = Talk(); yield return talk; }
    async Task Talk(bool stay = false)
    {
        if (await Engine.Get("notices", Wire.Default.NoticeData) is not { Error: null, Tell: { } t } d) { talk.Content = Soft("The app's engine did not answer. Close the app and open it again."); return; } if (open != "tell") return;
        static void Set(string key, bool? on = null, int? n = null) => _ = Engine.Post("notices", new Ask { Op = "set", Key = key, On = on, N = n });
        var all = new StackPanel { Spacing = 40 }; talk.Content = all;
        var main = Switch(t.On, async on => { await Tell.Switch(on); await Talk(true); if (on) MainWindow.Now.Say("Looking for the first news. It takes a moment."); });
        all.Children.Add(Group(null, Line("Notifications", "Messages from Windows, only about what you choose here. Your list is compared on this PC; the sites are only asked what is new.", main))); if (stay) { all.UpdateLayout(); main.Focus(FocusState.Programmatic); }       // the page is new, the keyboard stays on the switch
        if (t.On && Tell.Blocked) all.Children.Add(Group(null, Line("Windows keeps them back", "Notifications are switched off for Otium, or for every app, in the settings of Windows.", Look.Button("Open the settings of Windows", "Small", () => _ = Windows.System.Launcher.LaunchUriAsync(new("ms-settings:notifications"))))));
        var kinds = new List<UIElement>();
        foreach (var k in t.Kinds)
        {
            FrameworkElement? cut = k.Key == "deals" ? Line("Tell me from", null, Pills(t.Cut.ToString(), v => Set("cut", n: int.Parse(v)), ("25", "25% off"), ("50", "50% off"), ("75", "75% off"))) : null;
            var line = Line(k.Label, k.About, Switch(k.On, on => { Set(k.Key, on); if (cut is not null) Look.Show(cut, on); })); if (cut is null) { kinds.Add(line); continue; }
            Look.Show(cut, k.On); kinds.Add(new StackPanel { Children = { line, cut } });
        }
        all.Children.Add(Group("What you hear about", [.. kinds])); if (d.Needs is not null) all.Children.Add(Soft(d.Needs)); if (!t.On) return;
        ComboBox Hour(string name, string key, int now)
        {
            var c = new ComboBox { Height = 42, CornerRadius = new(21), Padding = new(18, 0, 0, 0), FontSize = 14, MinWidth = 104, BorderThickness = new(0) }; AutomationProperties.SetName(c, name); for (var h = 0; h < 24; h++) c.Items.Add(new ComboBoxItem { Content = new TimeOnly(h, 0).ToShortTimeString(), Tag = h });
            c.SelectedIndex = now; c.SelectionChanged += (_, _) => Set(key, n: c.SelectedIndex); return c;
        }
        var to = new TextBlock { Text = "to", VerticalAlignment = VerticalAlignment.Center, Opacity = 0.72 }; var hours = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12, Children = { Hour("Quiet from", "late", t.Late), to, Hour("Quiet until", "early", t.Early) } }; var span = Line("The quiet hours", null, hours); Look.Show(span, t.Night);
        var when = new List<UIElement> { new StackPanel { Children = { Line("Quiet at night", "What comes in the night is shown in the morning.", Switch(t.Night, on => { Set("night", on); Look.Show(span, on); })), span } } };
        if (!Place.Store) when.Add(Line("Also when Otium is closed", "Windows starts Otium every four hours for about a minute, without a window, and it closes again by itself.", Switch(t.Closed, async on => { if (await Tell.Always(on) || !on) Set("closed", on); else { MainWindow.Now.Say("Windows did not allow it"); await Talk(); } })));
        when.Add(Line("See how one looks", null, Look.Button("Show me one", "Small", () => Tell.Show(new Notice { Id = "all", Kind = "sample", Title = "This is how Otium tells you", Text = "A click brings you to what it is about." }))));
        all.Children.Add(Group("When", [.. when])); all.Children.Add(Look.Across(Look.Button("What you were told so far", "Small", MainWindow.Now.Notices)));
    }

    /* ------------------------------------------------ accounts */
    IEnumerable<UIElement> Accounts()
    {
        yield return new StackPanel { Spacing = 14, Children = {
            new TextBlock { Text = "Connect the sites you already use and your lists come here by themselves. The app never asks for a password: you sign in on the site itself, give a public name, or hand over the file the site lets you download.", Style = Look.Of("Soft"), FontSize = 15 }, new AccountsView() } };
        yield return Group(null, Line("Update my sites", "What you rate and mark here, brought to IMDb, Letterboxd and the others.", Look.Button("Open", "Small", MainWindow.Now.Sites)), Line("Update every account now", "They also update by themselves, twice a day while the app is used.", Look.Button("Update", "Small", async () =>
        {
            if (await Engine.Post("sync", new Ask()) is null) { MainWindow.Now.Say("The app's engine did not answer. Try again."); return; } MainWindow.Now.Say("Updating everything. This takes a minute or two."); _ = MainWindow.Now.Watch(true);
        })));
    }

    /* ------------------------------------------------ online sync */
    readonly ContentControl online = new() { HorizontalContentAlignment = HorizontalAlignment.Stretch, IsTabStop = false }; string drawn = "";
    IEnumerable<UIElement> Online() { drawn = ""; _ = Cloud.Follow(); yield return online; }
    void Drawn()
    {
        if (open != "cloud" || Cloud.Now is not { } d) return; var stamp = $"{d.On}{d.Email}{d.Waiting}{d.Busy}{d.Problem}{d.When}{string.Join('|', d.Pcs.Select(p => p.Label + p.Text))}"; if (stamp == drawn) return; drawn = stamp;
        static StackPanel Row(params Button[] all) { var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 }; foreach (var b in all) p.Children.Add(b); return p; }
        var parts = new StackPanel { Spacing = 40 }; online.Content = parts;
        if (d.Waiting != "") { parts.Children.Add(Group(null, Line("Google is open in your browser", "Choose your account there and tick the box for Otium's own folder. The rest goes by itself.", Row(Look.Button("Open the page again", "Small", () => Look.Browse(d.Waiting)), Look.Button("Cancel", "Small", () => _ = Cloud.Do("cancel")))))); return; }
        if (!d.On)
        {
            parts.Children.Add(Group(null, Line("The same library on every PC", "Sign in with Google here and on your other PCs. What you rate, plan, note and change on one is then on all of them. If you have no name or picture in Otium yet, it takes those of your Google account.", Look.Button("Sign in with Google", "Act", () => _ = Cloud.SignIn()))));
            parts.Children.Add(Group("Where it is kept", Line("In your own Google Drive", "In a hidden folder that only Otium can open. Otium cannot see your other files, and no server of Otium has a copy.", null), Line("What stays on this PC", "Your sign-ins to other sites, your keys, and the files you handed over.", null))); return;
        }
        var state = d.Busy ? "Bringing everything together" : d.Problem != "" ? d.Problem : d.When != "" ? $"Everything is in sync, checked {d.When}" : "Signed in"; var again = d.Problem.Contains("Sign in");
        parts.Children.Add(Group(null, Line(d.Email != "" ? d.Email : "Signed in with Google", state, again ? Look.Button("Sign in again", "Small", () => _ = Cloud.SignIn()) : d.Busy ? null : Look.Button("Sync now", "Small", () => _ = Cloud.Do("now")))));
        if (d.Pcs.Count > 0) parts.Children.Add(Group("Your PCs", [.. d.Pcs.Select(p => Line(p.Label, p.Text, null))]));
        parts.Children.Add(Group("Leaving",
            Line("Sign out on this PC", "Your library stays here and on your other PCs. They just no longer follow each other.", Look.Button("Sign out", "Small", () => _ = Cloud.Do("out"))),
            Line("Delete the online copy", "Your Google Drive is emptied of it, and every PC is signed out. Each keeps the library it has.", Look.Button("Delete", "Small", async () => { if (await MainWindow.Now.Sure("Delete the online copy?", "It cannot be brought back, but nothing is lost: every PC keeps its library. Your PCs no longer follow each other until you sign in again.", "Delete it")) await Cloud.Do("erase"); }))));
    }

    /* ------------------------------------------------ updates */
    readonly ContentControl newer = new() { HorizontalContentAlignment = HorizontalAlignment.Stretch, IsTabStop = false }; readonly DispatcherTimer look = new() { Interval = TimeSpan.FromMilliseconds(600) }; string known = ""; Gauge? gauge; TextBlock? coming;
    IEnumerable<UIElement> News() { known = ""; (gauge, coming) = (null, null); _ = First(); yield return newer; async Task First() { if (await Updates.Read() is { } u) Draw(u); } }
    static double Part(UpdateData u) => u.Size > 0 ? (double)u.Done / u.Size : 0;
    static string Getting(UpdateData u) => $"Getting version {u.Version}, {Math.Floor(Part(u) * 100):0}%";
    void Draw(UpdateData u)
    {
        if (open != "updates") { look.Stop(); return; } if (u.State is "checking" or "downloading") look.Start(); else look.Stop();
        // While it is coming only the number and the bar move. The rest of the page, and what the keyboard stands on, stays as it is.
        if (u.State == "downloading" && gauge is not null && coming is not null) { coming.Text = Getting(u); gauge.To(Part(u)); }
        else if (u.State == "ready" && gauge is { } full) { gauge = null; full.To(1, 350); if (coming is not null) coming.Text = Getting(u); var end = full.DispatcherQueue.CreateTimer(); end.Interval = TimeSpan.FromMilliseconds(Look.Motion ? 480 : 0); end.IsRepeating = false; end.Tick += (_, _) => Draw(Updates.Now ?? u); end.Start(); return; }
        var stamp = $"{u.State}{u.Version}{u.Auto}{u.Channel}{u.Stuck}{u.Problem}"; if (stamp == known) return; known = stamp;       // a switch is not taken from under your hand
        if (Place.Store)
        {
            var on = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 }; if (u.News.Count > 0) on.Children.Add(Look.Button($"What is new in {u.Now}", "Small", () => MainWindow.Now.News(u)));
            on.Children.Add(Look.Button("Open the Store", "Small", () => _ = Windows.System.Launcher.LaunchUriAsync(new("ms-windows-store://downloadsandupdates"))));
            newer.Content = Group(null, Line($"You have version {u.Now}", "The Microsoft Store brings new versions by itself. Your library and settings stay as they are.", on)); return;
        }
        var big = u.State switch { "none" => $"Version {u.Now} is the newest", "checking" => "Looking for a newer version", "found" => $"Version {u.Version} is here", "downloading" => Getting(u), "ready" => $"Version {u.Version} is ready", _ => $"You have version {u.Now}" };
        var small = u.State switch { "ready" => u.Stuck != "" ? $"It did not go in last time: {u.Stuck.TrimEnd('.')}. Your library and settings are untouched." : "It goes in when you close the app. Your library and settings stay as they are.", "failed" => u.Problem, "found" => $"You have {u.Now}.", _ => "New versions come from the public releases on GitHub. Nothing about you is sent." };
        async void Ask_(Ask a) { await Engine.Post("update", a); look.Start(); if (await Updates.Read() is { } n) Draw(n); }
        var acts = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 }; if (u.News.Count > 0) acts.Children.Add(Look.Button($"What is new in {u.Now}", "Small", () => MainWindow.Now.News(u)));
        if (u.State == "ready") acts.Children.Add(u.Stuck != "" ? Look.Button("Install it now", "Small", () => _ = Updates.ByHand()) : Look.Button("Restart now", "Small", () => _ = Updates.Restart())); else if (u.State == "found") acts.Children.Add(Look.Button("Get it", "Small", () => Ask_(new Ask { Op = "get" }))); else if (u.State is not ("checking" or "downloading")) acts.Children.Add(Look.Button("Check now", "Small", () => Ask_(new Ask { Op = "check" })));
        var all = new List<UIElement> { Line(big, small, acts) }; (gauge, coming) = (null, null);
        if (u.State == "downloading") { coming = ((StackPanel)((Grid)all[0]).Children[0]).Children[0] as TextBlock; all.Add(gauge = new Gauge { Margin = new(0, 18, 0, 18) }); gauge.To(Part(u)); }
        all.Add(Line("Put new versions in by themselves", "They are fetched quietly and go in when you close the app.", Switch(u.Auto, on => Ask_(new Ask { Op = "set", On = on }))));
        all.Add(Line("Which versions", u.Channel == "beta" ? "Beta versions come earlier and may still have rough edges. You can go back at any time; the next finished version then takes over." : "The calm choice: only versions that are done.", Pills(u.Channel, v => { if (u.Channel != v) Ask_(new Ask { Op = "set", Value = v }); }, ("stable", "Finished"), ("beta", "Beta"))));
        newer.Content = Group(null, [.. all]);
    }

    /* ------------------------------------------------ data and about */
    static IEnumerable<UIElement> About()
    {
        var s = MainWindow.Now.State;
        yield return Group(null, Line("Your data folder", Place.Store ? "Your library, your choices and every picture are kept on this PC. Windows removes this folder together with the app, so copy it first if you want to keep it." : "Your library, your choices and every picture are kept on this PC, in your own folder.", Look.Button("Open", "Small", () => Look.Folder(MainWindow.Now.State.Home))));
        yield return new StackPanel { Spacing = 16, Children = {
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 16, Children = { Look.Mark(44), new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { new TextBlock { Text = "Otium", FontFamily = Look.Poster, FontSize = 34, LineHeight = 34, LineStackingStrategy = LineStackingStrategy.BlockLineHeight }, Soft($"Version {s.Version}. Latin for time that is your own.") } } } },
            Soft("This product uses the TMDB API but is not endorsed or certified by TMDB. Titles, episodes, covers and descriptions also come from Simkl, TVmaze (CC BY-SA), AniList, Kitsu, IGDB, Steam, GOG, Open Library, Apple Music and Apple Books, Deezer, MangaDex and Wikipedia. Trailers are played by YouTube and Steam. Each belongs to its owner."),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { Look.Button("The project on GitHub", "Small", () => Look.Browse("https://github.com/SpicyFalcon619/otium")), Look.Button("Report a problem", "Small", () => Look.Browse("https://github.com/SpicyFalcon619/otium/issues")) } } } };
    }

    public async Task Fresh() { if (open == "profile") await Card(); }
    public void Land() { if (side.Children.Cast<RadioButton>().FirstOrDefault(b => b.IsChecked == true) is { } b) b.Focus(FocusState.Programmatic); }
    public void Sleep() { if (asleep) return; asleep = true; wasAt = scroll.VerticalOffset; look.Stop(); head.Sleep(); covers.ItemsSource = null; }
    public async void Wake() { if (!asleep) return; asleep = false; UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); if (open == "profile") await Card(); else if (open == "look") Sample(); else if (open == "updates" && await Updates.Read() is { } u) Draw(u); }
}

/// Lines you put in order by dragging the handle, or with Ctrl and the arrow keys. Each has its own switch.
public sealed partial class Sorter : UserControl
{
    public sealed record Entry(string Key, string Label, bool On);
    const double High = 46; readonly StackPanel all = new(); readonly List<(Entry E, Grid Line, ToggleSwitch Switch)> lines = []; readonly bool one;
    public event Action<List<Entry>>? Changed;
    readonly DispatcherTimer edge = new() { Interval = TimeSpan.FromMilliseconds(16) };

    /// `one`: the last switch that is on stays on.
    public Sorter(List<Entry> of, bool one = false)
    {
        this.one = one; Content = all; Margin = new(-15, 0, -10, 0); edge.Tick += (_, _) => Roll(); Unloaded += (_, _) => edge.Stop();
        foreach (var e in of)
        {
            var hold = new ContentControl { IsTabStop = true, UseSystemFocusVisuals = true, CornerRadius = new(8), Width = 34, Height = 34, VerticalAlignment = VerticalAlignment.Center, HorizontalContentAlignment = HorizontalAlignment.Stretch, VerticalContentAlignment = VerticalAlignment.Stretch, ManipulationMode = Microsoft.UI.Xaml.Input.ManipulationModes.None, Content = new Grid { Background = Look.Ink(0), Children = { new FontIcon { Glyph = "\uE76F", FontSize = 15, Opacity = 0.7 } } } };
            AutomationProperties.SetName(hold, $"Move {e.Label}"); ToolTipService.SetToolTip(hold, "Drag it, or press Ctrl with the arrow up or down");
            var on = new ToggleSwitch { IsOn = e.On, OnContent = null, OffContent = null, MinWidth = 0, Margin = new(0, 0, -12, 0), VerticalAlignment = VerticalAlignment.Center }; AutomationProperties.SetName(on, e.Label);
            var line = new Grid { Height = High, ColumnSpacing = 10, CornerRadius = new(10), Padding = new(6, 0, 10, 0), Background = Look.Ink(0) }; foreach (var w in new[] { GridLength.Auto, new(1, GridUnitType.Star), GridLength.Auto }) line.ColumnDefinitions.Add(new() { Width = w });
            var name = new TextBlock { Text = e.Label, FontSize = 15, VerticalAlignment = VerticalAlignment.Center, Opacity = e.On ? 1 : 0.62 }; Grid.SetColumn(name, 1); Grid.SetColumn(on, 2); line.Children.Add(hold); line.Children.Add(name); line.Children.Add(on); all.Children.Add(line); lines.Add((e, line, on));
            on.Toggled += (_, _) => { if (!on.IsOn && one && !lines.Any(l => l.Switch.IsOn)) { on.IsOn = true; MainWindow.Now.Say("One section stays on"); return; } name.Opacity = on.IsOn ? 1 : 0.62; Tell(); };
            hold.PointerPressed += (_, p) => { if (!p.GetCurrentPoint(hold).Properties.IsLeftButtonPressed && p.Pointer.PointerDeviceType == Microsoft.UI.Input.PointerDeviceType.Mouse || !hold.CapturePointer(p.Pointer)) return; Lift(line, p.GetCurrentPoint(all).Position.Y); p.Handled = true; };
            hold.PointerMoved += (_, p) => { if (held is null) return; y = p.GetCurrentPoint(all).Position.Y; if (Motion.Up<ScrollViewer>(all) is { } s) inView = p.GetCurrentPoint(s).Position.Y; Drag(); };
            hold.PointerReleased += (_, p) => { hold.ReleasePointerCapture(p.Pointer); LetGo(); }; hold.PointerCaptureLost += (_, _) => LetGo();
            hold.KeyDown += (_, k) => { if (k.Key is not (VirtualKey.Up or VirtualKey.Down) || !Microsoft.UI.Input.InputKeyboardSource.GetKeyStateForCurrentThread(VirtualKey.Control).HasFlag(Windows.UI.Core.CoreVirtualKeyStates.Down)) return; k.Handled = true; var i = At(line); Move(i, i + (k.Key == VirtualKey.Up ? -1 : 1)); hold.Focus(FocusState.Keyboard); };
        }
    }
    int At(Grid line) => lines.FindIndex(l => ReferenceEquals(l.Line, line));
    void Tell() => Changed?.Invoke([.. lines.Select(l => l.E with { On = l.Switch.IsOn })]);
    public void Move(int from, int to) { if (to < 0 || to >= lines.Count || from == to) return; var l = lines[from]; lines.RemoveAt(from); lines.Insert(to, l); all.Children.Move((uint)from, (uint)to); Tell(); }

    Grid? held; int from, to; double y, y0, inView;
    void Lift(Grid line, double at) { held = line; from = to = At(line); y = y0 = at; inView = 200; line.Background = new SolidColorBrush(Prefs.Light ? Color.FromArgb(255, 255, 255, 255) : Color.FromArgb(255, 44, 44, 52)); Canvas.SetZIndex(line, 1); if (Look.Motion) foreach (var l in lines) if (l.Line != line) l.Line.TranslationTransition = new() { Duration = TimeSpan.FromMilliseconds(170) }; edge.Start(); }
    void Drag()
    {
        if (held is null) return; var by = Math.Clamp(y - y0, -from * High, (lines.Count - 1 - from) * High); held.Translation = new(0, (float)by, 0); to = Math.Clamp((int)Math.Round((from * High + by) / High), 0, lines.Count - 1);
        for (var i = 0; i < lines.Count; i++) if (i != from) lines[i].Line.Translation = new(0, (float)(i > from && i <= to ? -High : i < from && i >= to ? High : 0), 0);
    }
    /// Near the top or the bottom of the page the page comes along.
    void Roll()
    {
        if (held is null || Motion.Up<ScrollViewer>(all) is not { } s) return; var by = inView < 90 ? (inView - 90) / 7 : inView > s.ViewportHeight - 60 ? (inView - s.ViewportHeight + 60) / 7 : 0; if (by == 0) return;
        var was = s.VerticalOffset; s.ChangeView(null, was + by, null, true); y += Math.Clamp(was + by, 0, s.ScrollableHeight) - was; Drag();
    }
    void LetGo()
    {
        if (held is not { } line) return; held = null; edge.Stop(); foreach (var l in lines) { l.Line.TranslationTransition = null; l.Line.Translation = default; } line.Background = Look.Ink(0); Canvas.SetZIndex(line, 0); Move(from, to);
    }
}
