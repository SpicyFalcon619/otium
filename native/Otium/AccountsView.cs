using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.ApplicationModel.DataTransfer;
using Windows.Storage;
using Windows.UI;

namespace Otium;

/// One account: a line that says how it stands, and everything needed to connect it when you open it.
public sealed partial class AccountRow : UserControl
{
    readonly StackPanel more = new() { Spacing = 16, Margin = new(30, 4, 0, 22), MaxWidth = 720, HorizontalAlignment = HorizontalAlignment.Left };
    readonly Border dot = new() { Width = 10, Height = 10, CornerRadius = new(5), VerticalAlignment = VerticalAlignment.Center };
    readonly TextBlock name = new() { FontSize = 18, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }, group = new() { FontSize = 13, Opacity = 0.66 }, line = new() { FontSize = 14, Opacity = 0.8, VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis };
    readonly Button open;
    readonly AccountsView owner;
    Account a = new(); bool wide; string drawn = "";
    public string Key => a.Key;

    public AccountRow(AccountsView owner)
    {
        this.owner = owner;
        var head = new Grid { ColumnSpacing = 20, MinHeight = 72 }; head.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); head.ColumnDefinitions.Add(new() { Width = new(190) }); head.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); head.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { name, group } };
        open = Look.Button("", "Small", () => { wide = !wide; Draw(true); }); open.VerticalAlignment = VerticalAlignment.Center;
        Grid.SetColumn(words, 1); Grid.SetColumn(line, 2); Grid.SetColumn(open, 3); head.Children.Add(dot); head.Children.Add(words); head.Children.Add(line); head.Children.Add(open);
        Content = new StackPanel { Children = { head, more, new Border { Height = 1, Background = new SolidColorBrush(Color.FromArgb(0x1C, 255, 255, 255)) } } };
        AllowDrop = true;
        DragOver += (_, e) => { if (a.File) { e.AcceptedOperation = DataPackageOperation.Copy; e.DragUIOverride.Caption = $"Read it into {a.Name}"; } };
        Drop += async (_, e) => { if (a.File && e.DataView.Contains(StandardDataFormats.StorageItems)) foreach (var f in await e.DataView.GetStorageItemsAsync()) if (f is StorageFile s) await Take(s.Path); };
    }
    public void Fill(Account fresh) { a = fresh; if (a.Code != "" || a.State == "busy") wide = true; Draw(false); }
    public void Expand() { wide = true; Draw(true); }

    static TextBlock Soft(string t) => new() { Text = t, Style = Look.Of("Soft") };
    void Draw(bool force)
    {
        dot.Background = new SolidColorBrush(a.State switch { "ok" => Color.FromArgb(255, 120, 214, 150), "bad" => Color.FromArgb(255, 240, 170, 90), "busy" => Color.FromArgb(255, 140, 180, 255), _ => Color.FromArgb(0x40, 255, 255, 255) });
        name.Text = a.Name; group.Text = a.Group; line.Text = a.State == "bad" && a.Count > 0 ? a.Line + ". The last update failed" : a.Line;
        open.Content = wide ? "Close" : a.State is "ok" or "bad" ? "Manage" : a.State == "extra" ? "Add a key" : a.State == "busy" ? "Show" : "Connect"; Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(open, $"{open.Content} {a.Name}");
        Look.Show(more, wide);
        var stamp = $"{a.Key}{a.State}{a.Code}{a.Sends}{a.CanSend}{a.SignIn}{a.Problem}{a.Waiting}{string.Join(',', a.Options.Select(o => o.On))}{a.Value}";
        if (!wide || !force && stamp == drawn) return;          // while you are typing, an update never clears the box
        drawn = stamp; more.Children.Clear();
        more.Children.Add(Soft(a.Gives));
        if (a.Problem != "") more.Children.Add(new TextBlock { Text = a.Problem, FontSize = 14.5, TextWrapping = TextWrapping.Wrap, Foreground = new SolidColorBrush(Color.FromArgb(255, 246, 190, 120)) });
        if (a.Code != "")
        {
            more.Children.Add(Soft($"Type this code on {a.CodeUrl.Replace("https://", "")}. The app notices by itself when you are done."));
            more.Children.Add(new TextBlock { Text = a.Code, FontFamily = Look.Poster, FontSize = 72, CharacterSpacing = 120, IsTextSelectionEnabled = true });
            more.Children.Add(Line(Look.Button("Open the page", "Act", () => Look.Browse(a.CodeUrl)), Look.Button("Copy the code", "Act", () => { var p = new DataPackage(); p.SetText(a.Code); Clipboard.SetContent(p); MainWindow.Now.Say("Code copied"); }), Look.Button("Cancel", "Act", () => Go("disconnect"))));
            return;
        }
        if (a.State == "busy") { more.Children.Add(Soft(a.Line + ". This can take a minute. You can go on using the app.")); return; }
        if (a.State != "ok") Steps();
        if (a.Mode == "code" && a.State != "ok") more.Children.Add(Line(Look.Button($"Connect {a.Name}", "Act", async () => { var got = await owner.Post("connect", new Ask { Service = a.Key }); if (got?.Url is { } u) Look.Browse(u); })));
        if (a.Options.Count > 1) { var pick = Line(); pick.Children.Add(Soft("Account on this PC:")); foreach (var o in a.Options) { var b = new RadioButton { Content = o.Label, IsChecked = o.On, Style = Look.Of("Pill"), GroupName = "steam" }; b.Click += (_, _) => { if (!o.On) Go("connect", o.Value); }; pick.Children.Add(b); } more.Children.Add(pick); }
        if (a.Ask != "" && !(a.Mode == "auto" && a.State != "ok" && a.Options.Count == 0))
        {
            var secret = new PasswordBox { PlaceholderText = a.Ask, Width = 340, Height = 42, FontSize = 15, Padding = new(16, 9, 12, 8), CornerRadius = new(21) }; var plain = new TextBox { Text = a.Value, PlaceholderText = a.Ask, Width = 340, Style = Look.Of("Field") };
            void Send() => Go("connect", a.Secret ? secret.Password : plain.Text);
            (a.Secret ? (UIElement)secret : plain).KeyDown += (_, e) => { if (e.Key == Windows.System.VirtualKey.Enter) Send(); };
            more.Children.Add(Line(a.Secret ? secret : plain, Look.Button(a.State == "ok" ? "Save" : a.Mode == "auto" || a.Key == "tmdb" ? "Save the key" : "Connect", "Act", Send)));
        }
        if (a.File) more.Children.Add(Line(Look.Button(a.State == "ok" ? "Choose a newer file" : "Choose the file", "Act", Choose), Soft("or drop it here")));
        if (a.State is "ok" or "bad")
        {
            if (a.CanSend)
            {
                var on = new ToggleSwitch { IsOn = a.Sends, OnContent = $"What you add, rate or finish here also goes to {a.Name}", OffContent = $"Send what you add here to {a.Name} too" };
                on.Toggled += async (_, _) => { if (on.IsOn == a.Sends) return; if (on.IsOn && !await MainWindow.Now.Sure($"Send your changes to {a.Name}?", $"Titles you add, rate or finish here are also changed on your {a.Name} account. Nothing is ever deleted there. You can switch this off at any time.", "Turn on")) { on.IsOn = false; return; } a.Sends = on.IsOn; await owner.Post("sending", new Ask { Service = a.Key, On = on.IsOn }); };
                more.Children.Add(on);
            }
            else if (a.SignIn) more.Children.Add(Line(Look.Button($"Sign in to {a.Name}", "Act", async () => { var got = await owner.Post("signin", new Ask { Service = a.Key }); if (got?.Url is { } u) Look.Browse(u); }), Soft("so what you add here can go there too")));
            else if (a.Key is "imdb" or "letterboxd" or "steam" or "epic") more.Children.Add(Soft($"{a.Name} takes no changes from other apps. When you add something here, its page gets a button that opens the right place on {a.Name}, so it is one click for you."));
            if (a.Waiting > 0 && a.Key is "letterboxd" or "mal" or "anilist") more.Children.Add(Line(Soft($"{a.Waiting:N0} titles are on your other sites but not here."), Look.Button("Show the import file", "Small", async () => await owner.Post("open-folder", new Ask())), Look.Button("Import page", "Small", () => Look.Browse(a.Key switch { "letterboxd" => "https://letterboxd.com/import/", "mal" => "https://myanimelist.net/import.php", _ => "https://anilist.co/settings/import" }))));
            more.Children.Add(a.Key == "tmdb" ? Line(Look.Button("Forget the key", "Small", () => Go("disconnect"))) : Line(Look.Button("Update now", "Small", () => Go("connect", a.Mode == "name" ? a.Value : null)), Look.Button("Disconnect", "Small", async () => { if (await MainWindow.Now.Sure($"Disconnect {a.Name}?", $"Titles that only came from {a.Name} leave this app. Nothing changes on {a.Name} itself, and you can connect it again whenever you like.", "Disconnect")) Go("disconnect"); })));
        }
    }
    void Steps()
    {
        // one grid for all steps, so the numbers stand level with their words and the buttons under each other
        var list = new Grid { ColumnSpacing = 14, RowSpacing = 10 }; var n = 0; foreach (var w in new[] { new GridLength(18), new(1, GridUnitType.Star), GridLength.Auto }) list.ColumnDefinitions.Add(new() { Width = w });
        void Put(FrameworkElement e, int column) { e.VerticalAlignment = VerticalAlignment.Center; Grid.SetRow(e, n); Grid.SetColumn(e, column); list.Children.Add(e); }
        foreach (var s in a.Steps)
        {
            list.RowDefinitions.Add(new() { Height = GridLength.Auto });
            Put(new TextBlock { Text = (n + 1).ToString(), FontFamily = Look.Poster, FontSize = 20, Opacity = 0.6 }, 0); Put(new TextBlock { Text = s.Text, FontSize = 15, TextWrapping = TextWrapping.Wrap }, 1);
            if (s.Url != "") Put(Look.Button(s.Label, "Small", () => Look.Browse(s.Url)), 2);
            n++;
        }
        more.Children.Add(list);
    }
    static StackPanel Line(params UIElement[] all) { var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 }; foreach (var e in all) { if (e is FrameworkElement f) f.VerticalAlignment = VerticalAlignment.Center; p.Children.Add(e); } return p; }
    async void Go(string what, string? value = null) => await owner.Post(what, new Ask { Service = a.Key, Value = value });
    async Task Take(string path) => await owner.Post("file", new Ask { Service = a.Key, Path = path });
    async void Choose()
    {
        var pick = new Microsoft.Windows.Storage.Pickers.FileOpenPicker(MainWindow.Now.AppWindow.Id) { SuggestedStartLocation = Microsoft.Windows.Storage.Pickers.PickerLocationId.Downloads };
        foreach (var x in a.Accept.Split(',')) pick.FileTypeFilter.Add(x);
        if (await pick.PickSingleFileAsync() is { } f) await Take(f.Path);
    }
}

/// Every account in one list, then the few settings there are.
public sealed partial class AccountsView : UserControl, IScreen
{
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly StackPanel list = new(), page = new() { Margin = new(56, 66, 56, 60), HorizontalAlignment = HorizontalAlignment.Left };
    readonly DispatcherTimer poll = new() { Interval = TimeSpan.FromSeconds(2) };
    readonly bool first;
    public Color Ground => Color.FromArgb(255, 14, 14, 18);
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;
    public int Connected { get; private set; }

    public AccountsView(bool first = false)
    {
        this.first = first;
        if (!first)
        {
            page.Children.Add(new TextBlock { Text = "Accounts", FontFamily = Look.Poster, FontSize = 54 });
            page.Children.Add(new TextBlock { Text = "Connect the sites you already use and your lists come here by themselves. The app never asks for a password: you sign in on the site itself, give a public name, or hand over the file the site lets you download.", Style = Look.Of("Soft"), FontSize = 15, MaxWidth = 720, HorizontalAlignment = HorizontalAlignment.Left, Margin = new(0, 6, 0, 18) });
        }
        else { page.Margin = new(0); page.HorizontalAlignment = HorizontalAlignment.Stretch; }
        page.Children.Add(list);
        if (!first) page.Children.Add(Settings());
        scroll.Content = page; Content = first ? page0() : new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } };
        SizeChanged += (_, e) => { if (!first) page.Width = Math.Min(1120, e.NewSize.Width - 112); };
        scroll.ViewChanged += (_, _) => Moved?.Invoke();
        poll.Tick += (_, _) => _ = Load(); Unloaded += (_, _) => poll.Stop();
        _ = Load();
        UIElement page0() { scroll.Content = null; return page; }
    }
    public async Task Load()
    {
        var got = await Engine.Get("accounts", Wire.Default.AccountsData);
        if (got is null) return;
        if (list.Children.Count != got.Accounts.Count) { list.Children.Clear(); foreach (var _ in got.Accounts) list.Children.Add(new AccountRow(this)); }
        for (var i = 0; i < got.Accounts.Count; i++) ((AccountRow)list.Children[i]).Fill(got.Accounts[i]);
        var done = got.Accounts.Count(a => a.State == "ok"); if (done != Connected) { var had = Connected; Connected = done; if (seen) { MainWindow.Now.Changed(this); if (done > had) _ = MainWindow.Now.Watch(false); } } seen = true;
        if (got.Accounts.Any(a => a.State == "busy") || waitForSite > Environment.TickCount64) poll.Start(); else poll.Stop();
    }
    long waitForSite; bool seen;
    public async Task<Answer?> Post(string what, Ask body)
    {
        var a = await Engine.Post(what, body);
        if (a is null) MainWindow.Now.Say("The app's engine did not answer. Try again."); else if (a.Error is not null) MainWindow.Now.Say(char.ToUpper(a.Error[0]) + a.Error[1..]);
        if (what == "signin") waitForSite = Environment.TickCount64 + 600_000;
        await Load(); return a;
    }
    StackPanel Settings()
    {
        var all = new StackPanel { Spacing = 34, Margin = new(0, 44, 0, 0) };
        StackPanel Part(string head, params UIElement[] body) { var p = new StackPanel { Spacing = 12 }; p.Children.Add(new TextBlock { Text = head, Style = Look.Of("Head") }); foreach (var b in body) p.Children.Add(b); return p; }
        var name = new TextBox { Text = MainWindow.Now.State.Name, PlaceholderText = "Your name", Width = 300, Style = Look.Of("Field"), HorizontalAlignment = HorizontalAlignment.Left };
        name.LostFocus += async (_, _) => { if (name.Text.Trim() != MainWindow.Now.State.Name) { await Engine.Post("profile", new Ask { Name = name.Text }); await MainWindow.Now.Refresh(); MainWindow.Now.Changed(this); MainWindow.Now.Say("Name saved"); } };
        all.Children.Add(Part("Your name", name));
        all.Children.Add(Part("Sections to show", new TextBlock { Text = "Switch off what you never look at.", Style = Look.Of("Soft") }, Kinds(async k => { await Engine.Post("profile", new Ask { Kinds = k }); await MainWindow.Now.Refresh(); })));
        var up = Look.Button("Update every account now", "Small", async () => { if (await Engine.Post("sync", new Ask()) is null) { MainWindow.Now.Say("The app's engine did not answer. Try again."); return; } MainWindow.Now.Say("Updating everything. This takes a minute or two."); _ = MainWindow.Now.Watch(true); });
        var fold = Look.Button("Open my data folder", "Small", () => Look.Folder(MainWindow.Now.State.Home));
        all.Children.Add(Newer());
        all.Children.Add(Part("Your data", new TextBlock { Text = "Everything is kept on this PC, in your own folder. Accounts update by themselves twice a day while the app is used.", Style = Look.Of("Soft") }, new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { up, fold } }));
        all.Children.Add(Part("About", Look.Mark(44), new TextBlock { Style = Look.Of("Soft"), MaxWidth = 720, HorizontalAlignment = HorizontalAlignment.Left, Text = $"Otium {MainWindow.Now.State.Version}. Otium is the Latin word for time that is your own.\n\nThis product uses the TMDB API but is not endorsed or certified by TMDB. Titles, episodes, covers and descriptions also come from Simkl, TVmaze (CC BY-SA), AniList, Kitsu, Steam, Open Library, Apple Books, Deezer and Wikipedia. Trailers are played by YouTube and Steam. Each belongs to its owner." }));
        return all;
    }
    /// New versions: how it stands, which kind you want, and whether they go in by themselves.
    readonly StackPanel newer = new() { Spacing = 14 }; readonly DispatcherTimer look = new() { Interval = TimeSpan.FromMilliseconds(900) };
    StackPanel Newer() { look.Tick += async (_, _) => Draw(await Updates.Read()); Unloaded += (_, _) => look.Stop(); _ = First(); return newer; async Task First() => Draw(await Updates.Read()); }
    void Draw(UpdateData? u)
    {
        if (u is null) return; if (u.State is "checking" or "downloading") look.Start(); else look.Stop();
        newer.Children.Clear(); newer.Children.Add(new TextBlock { Text = "Updates", Style = Look.Of("Head") });
        var big = u.State switch { "none" => $"Version {u.Now} is the newest", "checking" => "Looking for a newer version", "found" => $"Version {u.Version} is here", "downloading" => $"Getting version {u.Version}, {(u.Size > 0 ? u.Done / u.Size : 0):P0}", "ready" => $"Version {u.Version} is ready", _ => $"You have version {u.Now}" };
        var small = u.State switch { "ready" => u.Stuck != "" ? $"It did not go in last time: {u.Stuck.TrimEnd('.')}. Your library and settings are untouched." : "It goes in when you close the app. Your library and settings stay as they are.", "failed" => u.Problem, "found" => $"You have {u.Now}.", _ => "New versions come from the public releases on GitHub. Nothing about you is sent." };
        newer.Children.Add(new StackPanel { Spacing = 2, Children = { new TextBlock { Text = big, FontSize = 16, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }, new TextBlock { Text = small, Style = Look.Of("Soft") } } });
        if (u.State == "downloading") newer.Children.Add(new ProgressBar { Maximum = Math.Max(1, u.Size), Value = u.Done, Width = 420, HorizontalAlignment = HorizontalAlignment.Left });
        async void Ask_(Ask a) { await Engine.Post("update", a); Draw(await Updates.Read()); look.Start(); }
        var acts = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 };
        if (u.State == "ready") acts.Children.Add(u.Stuck != "" ? Look.Button("Install it now", "Small", () => _ = Updates.ByHand()) : Look.Button("Restart now", "Small", () => _ = Updates.Restart())); else if (u.State == "found") acts.Children.Add(Look.Button("Get it", "Small", () => Ask_(new Ask { Op = "get" }))); else if (u.State is not ("checking" or "downloading")) acts.Children.Add(Look.Button("Check now", "Small", () => Ask_(new Ask { Op = "check" })));
        if (u.News.Count > 0) acts.Children.Add(Look.Button($"What is new in {u.Now}", "Small", () => MainWindow.Now.News(u))); newer.Children.Add(acts);
        var auto = new ToggleSwitch { Header = "Put new versions in by themselves", IsOn = u.Auto, OnContent = "On", OffContent = "Off" }; auto.Toggled += (_, _) => Ask_(new Ask { Op = "set", On = auto.IsOn }); newer.Children.Add(auto);
        var kinds = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        foreach (var (v, l) in new[] { ("stable", "Finished versions"), ("beta", "Beta, new things first") }) { var b = new RadioButton { Content = l, Style = Look.Of("Pill"), GroupName = "channel", IsChecked = u.Channel == v }; b.Click += (_, _) => { if (u.Channel != v) Ask_(new Ask { Op = "set", Value = v }); }; kinds.Children.Add(b); }
        newer.Children.Add(kinds); newer.Children.Add(new TextBlock { Text = u.Channel == "beta" ? "Beta versions come earlier and may still have rough edges. You can go back at any time; the next finished version then takes over." : "The calm choice: only versions that are done.", Style = Look.Of("Soft") });
    }
    /// The seven switches, also used on the first evening.
    public static UIElement Kinds(Action<List<string>> changed)
    {
        var on = MainWindow.Now.State.Kinds.ToHashSet(); var g = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        foreach (var (k, l) in MainWindow.Sections)
        {
            var b = new Microsoft.UI.Xaml.Controls.Primitives.ToggleButton { Content = l, IsChecked = on.Contains(k), Style = Look.Of("Chip") };
            b.Click += (_, _) => { if (b.IsChecked == true) on.Add(k); else on.Remove(k); if (on.Count == 0) { on.Add(k); b.IsChecked = true; } changed([.. MainWindow.Sections.Select(s => s.Key).Where(on.Contains)]); };
            g.Children.Add(b);
        }
        return g;
    }
    public Task Fresh() => Load();
    public void Land() { }
    public void Sleep() => poll.Stop();
    public void Wake() => _ = Load();
}
