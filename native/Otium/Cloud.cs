using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;

namespace Otium;

/// Online sync as the window sees it. The engine does the work; this only looks now and then whether another PC has brought something new.
public static class Cloud
{
    public static CloudData? Now { get; private set; }
    public static event Action? Told;
    static DispatcherTimer? timer; static int seen; static bool asking;

    /// Every 20 seconds while signed in, every 2 while something is going on, and not at all for everybody else.
    public static async Task Follow()
    {
        if (asking) return; asking = true;
        try
        {
            if (await Engine.Get("cloud", Wire.Default.CloudData) is not { Error: null } d) return;
            Now = d; var soon = d.Busy || d.Waiting != "";
            if (timer is null) { timer = new(); timer.Tick += (_, _) => _ = Follow(); }
            timer.Interval = TimeSpan.FromSeconds(soon ? 2 : 20); if (d.On || soon) timer.Start(); else timer.Stop();
            if (d.Rev != seen) { seen = d.Rev; await MainWindow.Now.Arrived(); }
            Told?.Invoke();
        }
        finally { asking = false; }
    }
    public static async Task<Answer?> Do(string op)
    {
        var a = await Engine.Post("cloud", new Ask { Op = op }, Wire.Default.Answer, op == "erase");
        if (a is null) MainWindow.Now.Say("The app's engine did not answer. Try again."); else if (a.Error is { Length: > 0 } e) MainWindow.Now.Say(char.ToUpper(e[0]) + e[1..]);
        await Follow(); return a;
    }
    public static async Task SignIn() { if (await Do("signin") is { Error: null, Url: { } u }) Look.Browse(u); }
}
