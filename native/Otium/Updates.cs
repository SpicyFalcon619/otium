using System.Diagnostics;
using Microsoft.UI.Xaml;

namespace Otium;

/// New versions arrive by themselves: fetched quietly, checked, and put in place when the app closes or when you say so.
public static class Updates
{
    public static UpdateData? Now { get; private set; }
    static readonly DispatcherTimer Watch = new(); static string told = "";

    public static async void Begin()
    {
        await Task.Delay(TimeSpan.FromSeconds(15)); await Look_(true);
        Watch.Tick += async (_, _) => { Watch.Stop(); await Look_(true); Next(); }; Next();
        if (Now is { Fresh: true } n) { MainWindow.Now.Say($"Otium is now version {n.Now}", News, "What is new"); await Engine.Post("update", new Ask { Op = "seen" }); }
    }
    /// Every four hours; after a miss (the PC has just woken, no network yet) sooner, and less often each time.
    static void Next() { missed = Now?.State == "failed" ? missed + 1 : 0; Watch.Interval = TimeSpan.FromMinutes(missed switch { 0 => 240, 1 => 2, 2 => 10, 3 => 30, _ => 120 }); Watch.Start(); }
    static int missed;
    public static async Task<UpdateData?> Read() => Now = await Engine.Get("update", Wire.Default.UpdateData) ?? Now;
    static async Task Look_(bool ask)
    {
        if (ask) await Engine.Post("update", new Ask { Op = "auto" });
        for (var i = 0; i < 240; i++) { await Read(); if (Now?.State is not ("checking" or "downloading")) break; await Task.Delay(2500); }
        if (Now is { State: "ready", Auto: true } r && told != r.Version && !r.Fresh)
        {
            told = r.Version;
            if (r.Stuck != "") MainWindow.Now.Say($"Version {r.Version} did not go in last time", ByHand, "Install it now"); else MainWindow.Now.Say($"Version {r.Version} is ready. It goes in when you close the app", Restart, "Restart now");
        }
    }
    public static Task News() { MainWindow.Now.News(Now); return Task.CompletedTask; }

    /// Starts the checked installer and closes the app; it opens again by itself.
    public static async Task Restart() { if (await Take() is { } file && Run(file, "/S", "/open")) await MainWindow.Now.Leave(); }
    /// The same with the installer's own window, which says what stands in the way.
    public static async Task ByHand() { if (await Take() is { } file && Run(file)) await MainWindow.Now.Leave(); }
    static async Task<string?> Take()
    {
        var a = await Engine.Post("update", new Ask { Op = "take" }); if (a?.Url is { } file) return file;
        MainWindow.Now.Say(a?.Error ?? "The update could not be started. Try again."); return null;
    }
    static bool Run(string file, params string[] with)
    {
        try { var s = new ProcessStartInfo(file) { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() }; foreach (var w in with) s.ArgumentList.Add(w); using var p = Process.Start(s); started = true; return p is not null; }
        catch (System.ComponentModel.Win32Exception) { MainWindow.Now.Say("Windows did not let the update start."); return false; }
    }
    static bool started;
    /// The window is going: put a waiting update in place without a word.
    public static async Task Leaving() { if (started || await Read() is not { State: "ready", Auto: true }) return; if ((await Engine.Post("update", new Ask { Op = "take" }))?.Url is { } file) Run(file, "/S"); }
}
