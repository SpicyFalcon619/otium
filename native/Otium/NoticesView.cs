using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// What Otium told you, newest first. A click leads to what it is about.
public sealed partial class NoticesView : UserControl, IScreen
{
    readonly ScrollViewer scroll = new() { HorizontalScrollMode = ScrollMode.Disabled, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsTabStop = false };
    readonly StackPanel list = new() { Spacing = 34, Margin = new(56, 30, 56, 60), MaxWidth = 940, HorizontalAlignment = HorizontalAlignment.Stretch }, acts = new() { Orientation = Orientation.Horizontal, Spacing = 10 };
    readonly TextBlock about = new() { Style = Look.Of("Soft"), FontSize = 15 }; bool asleep; int asked; double wasAt; string drawn = "";
    public Color Ground => Prefs.Room;
    public double Down => scroll.VerticalOffset;
    public event Action? Moved;

    public NoticesView()
    {
        var top = new StackPanel { Margin = new(56, 62, 56, 0), Spacing = 8, Children = { new TextBlock { Text = "Notifications", FontFamily = Look.Poster, FontSize = 54 }, about, new Border { Height = 6 }, Look.Across(acts) } };
        // The list keeps to the left edge of the page: a short line of text in the middle of a wide window belongs to nothing.
        var hold = new Grid(); hold.ColumnDefinitions.Add(new() { Width = new(1052, GridUnitType.Star), MaxWidth = 1052 }); hold.ColumnDefinitions.Add(new() { Width = new(0.001, GridUnitType.Star) }); hold.Children.Add(list);
        scroll.Content = new StackPanel { Children = { top, hold } }; Content = new Grid { Background = new SolidColorBrush(Ground), Children = { scroll } }; scroll.ViewChanged += (_, _) => Moved?.Invoke(); _ = Load();
    }
    async Task Load()
    {
        var me = ++asked; var d = await Engine.Get("notices", Wire.Default.NoticeData); if (me != asked || asleep) return;
        if (d is not { Error: null }) { about.Text = "The app's engine did not answer. Close the app and open it again."; return; }
        var stamp = $"{d.Tell.On}|{string.Join(",", d.Items.Select(n => n.Id + n.Read + n.Over))}"; if (stamp == drawn) return; drawn = stamp; list.Children.Clear(); acts.Children.Clear();
        if (!d.Tell.On)
        {
            about.Text = "Otium can tell you when a game is given away, when a game you want gets cheaper, when the next episode is out, and a few things more. You choose which. It is quiet until you switch it on.";
            acts.Children.Add(Look.Button("Choose what you hear about", "Lead", () => MainWindow.Now.Settings("tell")));
        }
        else
        {
            about.Text = d.Items.Count == 0 ? "Nothing yet. When there is something to tell, Windows shows it and it is kept here." : "The last sixty days. A click leads to what it is about.";
            acts.Children.Add(Look.Button("Choose what you hear about", "Small", () => MainWindow.Now.Settings("tell")));
            if (d.Items.Count > 0) acts.Children.Add(Look.Button("Empty the list", "Small", async () => { if (await MainWindow.Now.Sure("Empty the list?", "The messages here are removed. What has been told is not told again.", "Empty it")) { await Engine.Post("notices", new Ask { Op = "clear" }); await Load(); _ = MainWindow.Now.Attention(); } }));
        }
        foreach (var day in d.Items.GroupBy(n => n.When))
        {
            var p = new StackPanel { Spacing = 2, Children = { new TextBlock { Text = day.Key, Style = Look.Of("Head"), Margin = new(0, 0, 0, 8) } } }; foreach (var n in day) p.Children.Add(Row_(n)); list.Children.Add(p);
        }
        if (d.Items.Any(n => !n.Read)) { await Engine.Post("notices", new Ask { Op = "read" }); _ = MainWindow.Now.Attention(); }        // seen; the marks stay until you come again
    }
    Button Row_(Notice n)
    {
        var g = new Grid { ColumnSpacing = 18 }; foreach (var w in new[] { new GridLength(52), new(1, GridUnitType.Star), GridLength.Auto }) g.ColumnDefinitions.Add(new() { Width = w });
        var frame = new Grid { Width = 52, Height = n.Medium == "music" ? 52 : 74, CornerRadius = new(6), Background = Look.Ink(0x16), VerticalAlignment = VerticalAlignment.Center, Children = { new FontIcon { Glyph = Sign(n.Kind), FontSize = 18, Opacity = 0.8 } }, Opacity = n.Over ? 0.5 : 1 };
        var pic = new Image { Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }; frame.Children.Add(pic); _ = Paint(); async Task Paint() { if (await Art.Load(n.Poster ?? n.Wide, 104, () => !asleep, 148) is { } b) { pic.Source = b; Motion.FadeIn(pic); } }
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Spacing = 3, Children = { new TextBlock { Text = n.Title, FontSize = 15.5, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap }, new TextBlock { Text = n.Over ? "This is over." : n.Text, Style = Look.Of("Soft"), FontSize = 13.5, FontWeight = Microsoft.UI.Text.FontWeights.Normal } } }; Grid.SetColumn(words, 1);
        g.Children.Add(frame); g.Children.Add(words); if (!n.Read) { var dot = new Microsoft.UI.Xaml.Shapes.Ellipse { Width = 9, Height = 9, Style = Look.Of("LampFill"), VerticalAlignment = VerticalAlignment.Center }; Grid.SetColumn(dot, 2); g.Children.Add(dot); }
        var b = new Button { Style = Look.Of("Item"), Height = double.NaN, MinHeight = 94, Padding = new(12, 10, 18, 10), Margin = new(-12, 0, -12, 0), CornerRadius = new(12), Content = g }; AutomationProperties.SetName(b, $"{(n.Read ? "" : "New: ")}{n.Title}. {(n.Over ? "This is over." : n.Text)}"); b.Click += (_, _) => _ = Tell.Open(n.Id); return b;
    }
    static string Sign(string kind) => kind switch { "free" => "\uE719", "deals" => "\uE8EC", "episodes" => "\uE7F4", "music" => "\uE8D6", "marks" => "\uE734", "home" => "\uE80F", _ => "\uE787" };

    public Task Fresh() => Load();
    public void Land() { if (acts.Children.OfType<Button>().FirstOrDefault() is { } b) b.Focus(FocusState.Programmatic); }
    public void Sleep() { if (asleep) return; asleep = true; asked++; wasAt = scroll.VerticalOffset; list.Children.Clear(); drawn = ""; }
    public async void Wake() { if (!asleep) return; asleep = false; await Load(); UpdateLayout(); scroll.ChangeView(null, wasAt, null, true); }
}
