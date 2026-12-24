using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// The first evening: who you are, the accounts you have, and a few things you love. Every step can be skipped.
public sealed partial class WelcomeView : UserControl, IScreen
{
    readonly Grid root = new();
    readonly ItemsRepeater wall = new() { ItemTemplate = Look.TileT, Layout = new UniformGridLayout { MinItemWidth = 156, MinItemHeight = 234, MinColumnSpacing = 16, MinRowSpacing = 16 }, IsHitTestVisible = false, Opacity = 0, VerticalCacheLength = 0 };
    readonly Border stage = new();
    List<string> kinds; string name = ""; bool left;
    public Color Ground => Prefs.Dark;
    public bool Night => true;
    public double Down => 0;
    public event Action? Moved { add { } remove { } }

    public WelcomeView()
    {
        kinds = [.. MainWindow.Now.State.Kinds];
        wall.ElementPrepared += Look.Ready; wall.ElementClearing += Look.Gone;
        root.Background = new SolidColorBrush(Ground); root.RequestedTheme = ElementTheme.Dark;
        root.Children.Add(new ScrollViewer { Content = wall, IsHitTestVisible = false, IsTabStop = false, VerticalScrollBarVisibility = ScrollBarVisibility.Hidden, Margin = new(480, 0, 0, 0) });
        root.Children.Add(new Border { IsHitTestVisible = false, Background = new LinearGradientBrush { StartPoint = new(0, 0), EndPoint = new(1, 0), GradientStops = { new() { Offset = 0.38, Color = Ground }, new() { Offset = 0.72, Color = Color.FromArgb(0x66, 11, 11, 14) } } } });
        root.Children.Add(stage); Content = root; Hello(); _ = Fill();
    }
    async Task Fill()
    {
        for (var n = 0; n < 40; n++)                    // the first pictures arrive while you type your name
        {
            if (await Engine.Get("list?kind=movie&src=find", Wire.Default.ListData) is { Tiles.Count: > 20 } d) 
            {
                var some = d.Tiles.Take(30).ToList(); foreach (var t in some) t.Shape = "shot0";
                await Task.WhenAny(Task.WhenAll(some.Take(16).Select(t => Art.File_(t.Cover))), Task.Delay(6000));       // never a wall of empty frames
                if (!left) { wall.ItemsSource = some; if (Look.Motion) { wall.OpacityTransition = new() { Duration = TimeSpan.FromMilliseconds(700) }; } wall.Opacity = 0.55; }
                return;
            }
            await Task.Delay(3000); if (!IsLoaded && n > 2) return;
        }
    }
    static TextBlock Big(string t) => new() { Text = t, FontFamily = Look.Poster, FontSize = 72, LineHeight = 70, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, TextWrapping = TextWrapping.Wrap };
    static TextBlock Words(string t) => new() { Text = t, FontSize = 16, LineHeight = 25, Opacity = 0.86, TextWrapping = TextWrapping.Wrap };
    Button Lead(string t, Action a) { var b = Look.Button(t, "Act", a); b.Background = new SolidColorBrush(Microsoft.UI.Colors.White); b.Foreground = new SolidColorBrush(Ground); return b; }

    void Hello()
    {
        var box = new TextBox { PlaceholderText = "What should it call you?", Width = 340, Style = Look.Of("Field"), HorizontalAlignment = HorizontalAlignment.Left, Text = name };
        async void Next() { name = box.Text.Trim(); await Engine.Post("profile", new Ask { Name = name, Kinds = kinds }); await MainWindow.Now.Refresh(); Sites(); }
        box.KeyDown += (_, e) => { if (e.Key == Windows.System.VirtualKey.Enter) Next(); };
        stage.Child = new StackPanel
        {
            Spacing = 20, MaxWidth = 600, Margin = new(56, 40, 0, 0), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center,
            Children = { new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14, Margin = new(0, 0, 0, 4), Children = { Look.Mark(34), Look.Caps("Otium", 40) } }, Big("Everything you watch, play, read and hear"), Words("Your films, series, anime, games, manga, books and music in one place, with where you left off and what to try next. It stays on this PC."), box, new TextBlock { Text = "What are you into?", Style = Look.Of("Head"), Margin = new(0, 10, 0, -6) }, AccountsView.Kinds(k => kinds = k), new StackPanel { Orientation = Orientation.Horizontal, Margin = new(0, 14, 0, 0), Children = { Lead("Continue", Next) } } },
        };
        if (MainWindow.Now.State.Cloud) ((StackPanel)stage.Child).Children.Add(Elsewhere());
        DispatcherQueue.TryEnqueue(Microsoft.UI.Dispatching.DispatcherQueuePriority.Low, () => box.Focus(FocusState.Programmatic));
    }
    /// Somebody who has Otium on another PC skips all of this: one sign-in, and the library is here.
    StackPanel Elsewhere()
    {
        var words = new TextBlock { Text = "Do you have Otium on another PC?", FontSize = 14, Opacity = 0.8, VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap, MaxWidth = 380 }; var on = Look.Button("Sign in with Google", "Small", () => _ = Cloud.SignIn()); var there = false;
        async void Heard()
        {
            if (there || Cloud.Now is not { } d) return;
            if (d.Waiting != "") { words.Text = "Google is open in your browser. Accept there, and your library comes here."; return; }
            if (!d.On) { words.Text = "Do you have Otium on another PC?"; return; }
            Look.Show(on, false); if (d.Problem != "") { words.Text = d.Problem; return; }
            if (d.Busy || d.Pcs.Count == 0) { words.Text = "Bringing your library here"; return; }
            if (d.Pcs.Count == 1) { words.Text = "You are signed in, and this is your first PC. Go on here; the next one will have everything."; return; }
            there = true; await Engine.Post("profile", new Ask { Welcomed = true }); await MainWindow.Now.Refresh(); MainWindow.Now.Home(); MainWindow.Now.Say("Your library is here");
        }
        var row = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14, Margin = new(0, 6, 0, 0), Children = { words, on } }; row.Loaded += (_, _) => { Cloud.Told += Heard; Heard(); }; row.Unloaded += (_, _) => Cloud.Told -= Heard; return row;
    }
    void Sites()
    {
        wall.ItemsSource = null; left = true;
        var all = new StackPanel { Spacing = 14, MaxWidth = 980, Margin = new(56, 76, 56, 60), HorizontalAlignment = HorizontalAlignment.Left };
        all.Children.Add(Big("Do you keep lists somewhere?")); all.Children.Add(Words("Connect the sites you use and everything in them comes here. One is enough to start, and none is fine too: you can always do this later in Settings."));
        all.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Margin = new(0, 6, 0, 10), Children = { Lead("Continue", Love), Look.Button("Back", "Act", Hello) } }); all.Children.Add(new AccountsView());
        stage.Child = new ScrollViewer { Content = all, IsTabStop = false };
    }
    async void Love()
    {
        var picked = new HashSet<string>(); var tiles = new System.Collections.ObjectModel.ObservableCollection<Tile>();
        var go = Lead("Start", async () => { MainWindow.Now.Say(picked.Count > 0 ? "Looking for things like those. Your first suggestions get better in a minute." : "Welcome"); await Engine.Post("love", new Ask { Keys = [.. picked] }); await Engine.Post("profile", new Ask { Welcomed = true }); await MainWindow.Now.Refresh(); MainWindow.Now.Home(); });
        var note = Words("Getting some titles"); var frames = Waiting.Grid("tall"); var grid = new ItemsRepeater { ItemTemplate = Look.TileT, Layout = new UniformGridLayout { MinItemWidth = 156, MinItemHeight = 284, MinColumnSpacing = 18, MinRowSpacing = 18 }, VerticalCacheLength = 0.5 };
        grid.ElementPrepared += Look.Ready; grid.ElementClearing += Look.Gone;
        var all = new StackPanel { Spacing = 14, Margin = new(56, 76, 40, 60) }; all.Children.Add(Big("Choose a few you love")); all.Children.Add(Words("Suggestions start from these. Five or more works well."));
        all.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Margin = new(0, 6, 0, 14), Children = { go, Look.Button("Back", "Act", Sites) } }); all.Children.Add(note); all.Children.Add(new Grid { Children = { frames, grid } }); frames.Show();
        stage.Child = new ScrollViewer { Content = all, IsTabStop = false };
        MainWindow.Now.Choose = t => { if (t.Key is not { } k) return; if (!picked.Remove(k)) picked.Add(k); t.Loved = picked.Contains(k); go.Content = picked.Count > 0 ? $"Start with {picked.Count}" : "Start"; };
        grid.ItemsSource = tiles;
        var rest = new List<List<Tile>>(); var told = new HashSet<string>();
        for (var n = 0; n < 20 && tiles.Count == 0; n++)
        {
            var wait = kinds.Where(k => k != "music" || kinds.Count == 1).Select(k => Engine.Get($"first?kind={k}", Wire.Default.ListData)).ToList();
            while (wait.Count > 0)                      // whichever catalogue answers first is shown first
            {
                var one = await Task.WhenAny(wait); wait.Remove(one);
                if (await one is not { Error: null } l || !grid.IsLoaded && tiles.Count > 0) continue;
                var good = l.Tiles.Where(t => t.Key is not null && told.Add(t.Saga ?? t.Key)).ToList();         // a story is there once: not as an anime and as a manga again
                 foreach (var t in good) t.Shape = t.Kind == "music" ? "square" : "tall";
                note.Visibility = Visibility.Collapsed; frames.Done(); foreach (var t in good.Take(14)) tiles.Add(t); rest.Add([.. good.Skip(14).Take(30)]);
            }
            if (tiles.Count == 0) { note.Text = "Still looking. Check that you are online, or press Start to go on without."; await Task.Delay(3000); if (!IsLoaded) return; }
        }
        for (var i = 0; i < 30; i++) foreach (var r in rest) if (i < r.Count) tiles.Add(r[i]);
    }
    public Task Fresh() => Task.CompletedTask;
    public void Land() { }
    public void Sleep() { }
    public void Wake() { }
}
