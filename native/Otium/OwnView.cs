using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace Otium;

/// What you did with a title: where it stands, your rating, how far you are. Made once; afterwards only what changed is drawn again, so a button stays where it is under the mouse.
public sealed partial class OwnView : UserControl
{
    static readonly string[] Words = ["", "Unbearable", "Awful", "Bad", "Weak", "So so", "Fine", "Good", "Very good", "Great", "A favourite"];
    readonly List<(string Value, RadioButton B)> states = []; readonly List<Button> dots = [];
    readonly TextBlock said = new() { Style = Look.Of("Soft"), VerticalAlignment = VerticalAlignment.Center, Margin = new(10, 0, 0, 0) }, count = new() { FontSize = 15, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center, MinWidth = 130, TextAlignment = TextAlignment.Center };
    readonly StackPanel counter = new() { Orientation = Orientation.Horizontal, Spacing = 10 };
    readonly Func<Color> accent; TitleData d; int over;     // the number under the mouse

    public OwnView(TitleData of, Action<Ask, string?> act, Func<Color> accent)
    {
        (d, this.accent) = (of, accent);
        var line = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        foreach (var s in of.Statuses)
        {
            var b = new RadioButton { Content = s.Label, Style = Look.Of("Pill"), GroupName = "status" + GetHashCode() };
            b.Click += (_, _) => { if (d.Status != s.Value || !d.Mine) act(new Ask { Op = "set", Status = s.Value }, $"{d.Title}: {s.Label.ToLower()}"); }; states.Add((s.Value, b)); line.Children.Add(b);
        }
        var rate = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 5, Background = Look.Ink(0) };
        for (var n = 1; n <= 10; n++)
        {
            var v = n; var b = new Button { Content = n.ToString(), Width = 36, Height = 36, Padding = new(0), CornerRadius = new(18), BorderThickness = new(0), FontSize = 14, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold }; AutomationProperties.SetName(b, $"Rate it {n} of 10");
            b.PointerEntered += (_, _) => { over = v; Numbers(); Motion.Spring(b, 1.14f); }; b.PointerExited += (_, _) => Motion.Spring(b, 1, 0.8f);
            b.GotFocus += (_, _) => { if (b.FocusState == FocusState.Keyboard) { over = v; Numbers(); } }; b.LostFocus += (_, _) => { over = 0; Numbers(); };
            b.Click += (_, _) => { over = 0; var off = Math.Round(d.MyRating) == v; act(new Ask { Op = "set", Rating = off ? 0 : v }, off ? "Rating removed" : $"You gave it {v}"); Motion.Pop(b); }; dots.Add(b); rate.Children.Add(b);
        }
        rate.PointerExited += (_, _) => { over = 0; Numbers(); }; rate.Children.Add(said);
        Button Step(string glyph, int by, string name) { var b = new Button { Style = Look.Of("Icon"), Content = glyph }; AutomationProperties.SetName(b, name); ToolTipService.SetToolTip(b, name); b.Click += (_, _) => act(new Ask { Op = "step", By = by }, null); return b; }
        counter.Children.Add(Step("\uE738", -1, "One less")); counter.Children.Add(count); counter.Children.Add(Step("\uE710", 1, "One more"));
        Content = new StackPanel { Spacing = 12, Children = { new TextBlock { Text = "Yours", Style = Look.Of("Head") }, Look.Across(line), rate, counter } };
        Show(of);
    }
    public void Show(TitleData now)
    {
        d = now; foreach (var (v, b) in states) b.IsChecked = d.Mine && v == d.Status;
        Look.Show(counter, d.Mine && d.Unit is not null); var one = d.Unit == "chapters" ? "Chapter" : "Episode"; count.Text = d.Total > 0 ? $"{one} {d.Done} of {d.Total}" : $"{one} {d.Done}"; Numbers();
    }
    static readonly SolidColorBrush Empty = Look.Ink(0x1F), Light = Look.Ink(255), Dark = new(Color.FromArgb(255, 11, 11, 14));
    void Numbers()
    {
        double to = over > 0 ? over : d.MyRating; var full = new SolidColorBrush(accent());
        for (var i = 0; i < dots.Count; i++) { var on = to >= i + 1 - 0.01; dots[i].Background = on ? full : Empty; dots[i].Foreground = on ? Dark : Light; }
        said.Text = over > 0 ? $"{over}: {Words[over]}" : to > 0 ? $"You gave it {to:0.#}" : "Not rated yet";
    }
}
