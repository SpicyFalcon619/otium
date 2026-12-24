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
    readonly TextBlock name = new() { FontSize = 18, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }, group = new() { FontSize = 13, Opacity = Prefs.Soft }, line = new() { FontSize = 14, Opacity = 0.8, VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis };
    readonly Button open;
    readonly AccountsView owner;
    Account a = new(); bool wide; string drawn = "";
    public string Key => a.Key;

    public AccountRow(AccountsView owner)
    {
        this.owner = owner;
        var head = new Grid { ColumnSpacing = 20, MinHeight = 72 }; head.ColumnDefinitions.Add(new() { Width = GridLength.Auto }); head.ColumnDefinitions.Add(new() { Width = new(190) }); head.ColumnDefinitions.Add(new() { Width = new(1, GridUnitType.Star) }); head.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { name, group } };
        open = Look.Button("", "Small", Press); open.VerticalAlignment = VerticalAlignment.Center;
        Grid.SetColumn(words, 1); Grid.SetColumn(line, 2); Grid.SetColumn(open, 3); head.Children.Add(dot); head.Children.Add(words); head.Children.Add(line); head.Children.Add(open);
        Content = new StackPanel { Children = { head, more, new Border { Height = 1, Background = Look.Ink(0x1C) } } };
        AllowDrop = true;
        DragOver += (_, e) => { if (a.File) { e.AcceptedOperation = DataPackageOperation.Copy; e.DragUIOverride.Caption = $"Read it into {a.Name}"; } };
        Drop += async (_, e) => { if (a.File && e.DataView.Contains(StandardDataFormats.StorageItems)) foreach (var f in await e.DataView.GetStorageItemsAsync()) if (f is StorageFile s) await Take(s.Path); };
    }
    public void Fill(Account fresh) { a = fresh; if (a.Code != "" || a.State == "busy") wide = true; Draw(false); }
    /// One click where one is enough: a site that only asks for your yes opens at once. The others show what they need first.
    void Press()
    {
        wide = !wide; Draw(true);
        if (wide && a is { State: "todo", Mode: "code" or "signin" }) Begin(); else if (wide && a is { State: "todo", Found: not "" }) Go("connect", a.Found);
    }
    async void Begin() { var got = await owner.Post(a.Mode == "code" ? "connect" : "signin", new Ask { Service = a.Key }); if (got?.Url is { } u) Look.Browse(u); }
    async void Fetch() { var page = a.Fetch; if (await owner.Post("fetch", new Ask { Service = a.Key }) is { Error: null }) Look.Browse(page); }
    public void Expand() { wide = true; Draw(true); }

    static TextBlock Soft(string t) => new() { Text = t, Style = Look.Of("Soft"), TextWrapping = TextWrapping.Wrap };
    void Draw(bool force)
    {
        dot.Background = a.State switch { "ok" => Tone(120, 214, 150), "bad" => Tone(240, 170, 90), "busy" => Tone(140, 180, 255), _ => Look.Ink(0x40) }; static SolidColorBrush Tone(byte r, byte g, byte b) => new(Prefs.On(Color.FromArgb(255, r, g, b)));
        name.Text = a.Name; group.Text = a.Group; line.Text = a.State == "bad" && a.Count > 0 ? a.Line + ". The last update failed" : a.Line;
        open.Content = wide ? "Close" : a.State is "ok" or "bad" ? "Manage" : a.State == "extra" ? "Add a key" : a.State == "busy" ? "Show" : "Connect"; Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(open, $"{open.Content} {a.Name}");
        Look.Show(more, wide);
        var stamp = $"{a.Key}{a.State}{a.Code}{a.Sends}{a.CanSend}{a.SignIn}{a.Problem}{a.Waiting}{a.Watching}{a.Got.Count}{string.Join(',', a.Options.Select(o => o.On))}{a.Value}";
        if (!wide || !force && stamp == drawn) return;          // while you are typing, an update never clears the box
        drawn = stamp; more.Children.Clear();
        more.Children.Add(Soft(a.Gives));
        if (a.Problem != "") more.Children.Add(new TextBlock { Text = a.Problem, FontSize = 14.5, TextWrapping = TextWrapping.Wrap, Foreground = new SolidColorBrush(Prefs.On(Color.FromArgb(255, 246, 190, 120), 4.8)) });
        if (a.CodeUrl != "")
        {
            more.Children.Add(Soft(a.Code == "" ? $"{a.Name} is open in your browser. Accept there, and your lists come here by themselves." : $"{a.Name} is open in your browser with this code filled in. Accept there, and your lists come here by themselves. If the box is empty, type the code."));
            if (a.Code != "") more.Children.Add(new TextBlock { Text = a.Code, FontFamily = Look.Poster, FontSize = 72, CharacterSpacing = 120, IsTextSelectionEnabled = true });
            var row = new List<UIElement> { Look.Button("Open the page again", "Act", () => Look.Browse(a.CodeUrl)) };
            if (a.Code != "") row.Add(Look.Button("Copy the code", "Act", () => { var p = new DataPackage(); p.SetText(a.Code); Clipboard.SetContent(p); MainWindow.Now.Say("Code copied"); }));
            row.Add(Look.Button("Cancel", "Act", () => Go("cancel"))); more.Children.Add(Line([.. row]));
            return;
        }
        if (a.Watching)
        {
            Steps();
            more.Children.Add(Soft((a.Got.Count > 0 ? $"Got {string.Join(" and ", a.Got)}. " : "") + $"Waiting for {string.Join(" and ", a.Left)}. Only files from {a.Name} are taken, and they stay in your Downloads folder too."));
            more.Children.Add(Line(Look.Button(a.Got.Count > 0 ? "That was all" : "Cancel", "Act", () => Go("cancel")), Look.Button("Choose the file myself", "Act", Choose)));
            return;
        }
        if (a.State == "busy") { more.Children.Add(Soft(a.Line + ". This can take a minute. You can go on using the app.")); return; }
        if (a.Fetch != "") more.Children.Add(Line(Look.Button(a.State == "todo" ? $"Get my lists from {a.Name}" : "Get a newer file", "Act", Fetch), Soft(a.State == "todo" ? "Opens the right page. The file is taken by itself when you have downloaded it." : "Opens the right page and takes the file by itself.")));
        if (a.State != "ok") { if (a.Steps.Count == 1 && a.Steps[0].Url == "") more.Children.Add(Soft(a.Steps[0].Text)); else Steps(); }
        if (a.Mode == "code" && a.State != "ok") more.Children.Add(Line(Look.Button($"Connect {a.Name}", "Act", Begin)));
        if (a.Mode == "signin" && a.State != "ok") more.Children.Add(Line(Look.Button($"Connect {a.Name}", "Act", Begin), Soft(a.File ? "or use a file:" : "or, without signing in, type your name:")));
        if (a.SignIn && a.State == "ok") more.Children.Add(Line(Look.Button($"Sign in to {a.Name}", "Act", Begin), Soft("so your list stays up to date by itself, private ones come too, and what you add here can go there")));
        var inside = a.Mode == "signin" && a.CanSend;       // signed in: a name or a file would change nothing any more
        if (a.Found != "" && a.State != "ok") more.Children.Add(Line(Look.Button($"Connect {a.Name}", "Act", () => Go("connect", a.Found)), Soft("or paste the link to another profile:")));
        if (a.Options.Count > 1) { var pick = new List<UIElement> { Soft("Account on this PC:") }; foreach (var o in a.Options) { var b = new RadioButton { Content = o.Label, IsChecked = o.On, Style = Look.Of("Pill"), GroupName = "steam" }; b.Click += (_, _) => { if (!o.On) Go("connect", o.Value); }; pick.Add(b); } more.Children.Add(Line([.. pick])); }
        if (a.Ask != "" && !inside && !(a.Mode == "auto" && a.State != "ok" && a.Options.Count == 0))
        {
            var secret = new PasswordBox { PlaceholderText = a.Ask, Width = 340, Height = 42, FontSize = 15, Padding = new(16, 9, 12, 8), CornerRadius = new(21) }; var plain = new TextBox { Text = a.Value, PlaceholderText = a.Ask, Width = 340, Style = Look.Of("Field") };
            void Send() => Go("connect", a.Secret ? secret.Password : plain.Text);
            (a.Secret ? (UIElement)secret : plain).KeyDown += (_, e) => { if (e.Key == Windows.System.VirtualKey.Enter) Send(); };
            more.Children.Add(Line(a.Secret ? secret : plain, Look.Button(a.State == "ok" ? "Save" : a.Mode == "auto" || a.Key == "tmdb" ? "Save the key" : "Connect", "Act", Send)));
        }
        if (a.File && !inside) more.Children.Add(Line(Look.Button("Choose a file myself", a.Fetch != "" || a.Mode == "signin" ? "Small" : "Act", Choose), Soft("or drop it here")));
        if (a.State is "ok" or "bad")
        {
            if (a.CanSend)
            {
                var on = new ToggleSwitch { IsOn = a.Sends, OnContent = $"What you add, rate or finish here also goes to {a.Name}", OffContent = $"Send what you add here to {a.Name} too" };
                on.Toggled += async (_, _) => { if (on.IsOn == a.Sends) return; if (on.IsOn && !await MainWindow.Now.Sure($"Send your changes to {a.Name}?", $"Titles you add, rate or finish here are also changed on your {a.Name} account. Nothing is ever deleted there. You can switch this off at any time.", "Turn on")) { on.IsOn = false; return; } a.Sends = on.IsOn; await owner.Post("sending", new Ask { Service = a.Key, On = on.IsOn }); };
                more.Children.Add(on);
            }
            else if (a.Key is "imdb" or "letterboxd") more.Children.Add(Line(Soft(a.Key == "imdb" ? "IMDb takes no changes from other apps. Otium lines up what is missing there and opens each page for you." : "Letterboxd takes no changes from other apps, but it takes a file. Otium makes one with everything that is new."), Look.Button("Update my sites", "Small", MainWindow.Now.Sites)));
            else if (a.Key is "steam" or "epic") more.Children.Add(Soft($"{a.Name} takes no changes from other apps. When you add something here, its page gets a button that opens the right place on {a.Name}, so it is one click for you."));
            if (a.Waiting > 0 && a.Key is "mal" or "anilist") more.Children.Add(Line(Soft($"{a.Waiting:N0} titles are on your other sites but not here."), Look.Button("Show the import file", "Small", async () => await owner.Post("open-folder", new Ask())), Look.Button("Import page", "Small", () => Look.Browse(a.Key == "mal" ? "https://myanimelist.net/import.php" : "https://anilist.co/settings/import"))));
            more.Children.Add(a.Key == "tmdb" ? Line(Look.Button("Forget the key", "Small", () => Go("disconnect"))) : Line(Look.Button("Update now", "Small", () => Go("refresh")), Look.Button("Disconnect", "Small", async () => { if (await MainWindow.Now.Sure($"Disconnect {a.Name}?", $"Titles that only came from {a.Name} leave this app. Nothing changes on {a.Name} itself, and you can connect it again whenever you like.", "Disconnect")) Go("disconnect"); })));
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
            var step = Look.Caps((n + 1).ToString(), 20); step.Opacity = 0.7; Put(step, 0); Put(new TextBlock { Text = s.Text, FontSize = 15, TextWrapping = TextWrapping.Wrap }, 1);
            if (s.Url != "") Put(Look.Button(s.Label, "Small", async () => { Look.Browse(s.Url); if (a.Fetch != "" && !a.Watching) await owner.Post("fetch", new Ask { Service = a.Key }); }), 2);      // whichever button they start with, the file is waited for
            n++;
        }
        more.Children.Add(list);
    }
    /// Things side by side. Words take the room that is left and go on in a second line, so nothing behind them is pushed out of the window.
    static Grid Line(params UIElement[] all)
    {
        var p = new Grid { ColumnSpacing = 10, HorizontalAlignment = HorizontalAlignment.Left };
        foreach (var e in all) { if (e is FrameworkElement f) { f.VerticalAlignment = VerticalAlignment.Center; Grid.SetColumn(f, p.ColumnDefinitions.Count); } p.ColumnDefinitions.Add(new() { Width = e is TextBlock { Text.Length: > 24 } ? new(1, GridUnitType.Star) : GridLength.Auto }); p.Children.Add(e); }
        return p;
    }
    async void Go(string what, string? value = null) => await owner.Post(what, new Ask { Service = a.Key, Value = value });
    async Task Take(string path) => await owner.Post("file", new Ask { Service = a.Key, Path = path });
    async void Choose()
    {
        var pick = new Microsoft.Windows.Storage.Pickers.FileOpenPicker(MainWindow.Now.AppWindow.Id) { SuggestedStartLocation = Microsoft.Windows.Storage.Pickers.PickerLocationId.Downloads };
        foreach (var x in a.Accept.Split(',')) pick.FileTypeFilter.Add(x);
        if (await pick.PickSingleFileAsync() is { } f) await Take(f.Path);
    }
}

/// Every account in one list. Settings shows it, and the first evening.
public sealed partial class AccountsView : UserControl
{
    readonly StackPanel list = new(); readonly List<AccountRow> rows = []; string order = ""; readonly DispatcherTimer poll = new() { Interval = TimeSpan.FromSeconds(2) };
    public int Connected { get; private set; }

    public AccountsView()
    {
        Content = list; poll.Tick += (_, _) => _ = Load(); Loaded += (_, _) => _ = Load(); Unloaded += (_, _) => poll.Stop();
    }
    public async Task Load()
    {
        var got = await Engine.Get("accounts", Wire.Default.AccountsData);
        if (got is null) return;
        // what takes one click comes first; what needs a file or a name after it
        var all = got.Accounts.OrderBy(a => !a.Easy).ToList(); var now = string.Join(',', all.Select(a => a.Key + a.Easy));
        if (now != order)
        {
            order = now; var had = rows.ToDictionary(r => r.Key); rows.Clear(); list.Children.Clear();
            foreach (var part in all.GroupBy(a => a.Easy)) { list.Children.Add(new TextBlock { Text = part.Key ? "One click" : "With a file or a name", Style = Look.Of("Head"), Margin = new(0, list.Children.Count == 0 ? 4 : 34, 0, 6) }); foreach (var a in part) { var r = had.GetValueOrDefault(a.Key) ?? new AccountRow(this); rows.Add(r); list.Children.Add(r); } }
        }
        for (var i = 0; i < all.Count; i++) rows[i].Fill(all[i]);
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
}
