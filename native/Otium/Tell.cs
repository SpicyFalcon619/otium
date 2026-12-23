using System.Diagnostics;
using System.Security;
using System.Text.RegularExpressions;
using Microsoft.UI.Xaml;
using Microsoft.Win32;
using Windows.Data.Xml.Dom;
using Windows.UI.Notifications;

namespace Otium;

/// The messages Windows shows for Otium. Nothing of this exists on the PC until it is switched on, and switching it off takes it away again.
/// Used without a window too: nothing of the screen may be made before Begin.
/// What there is to say, and when, is the engine's business (scripts/notices.py); here it is shown, and a click is brought to the right page.
public static partial class Tell
{
    // A test copy, on another port, has names of its own. The installer removes the plain ones together with the app.
    static readonly string own = Place.Store || Place.Port == "8765" ? "" : "-" + Place.Port;
    static readonly string Who = "SpicyFalcon619.Otium" + own, Task_ = "Otium news" + own, Word = Place.Store ? "otium-library" : "otium" + own;
    const string Classes = @"Software\Classes\";
    static readonly bool dry = Environment.GetEnvironmentVariable("OTIUM_TELL") is null && (Environment.GetEnvironmentVariable("EH_AUDIT") is not null || Environment.GetEnvironmentVariable("OTIUM_QUIET") is not null);       // a test copy writes down what it would have shown
    static string Exe => Environment.ProcessPath!;
    static string Note => Path.Combine(Place.Home, "asked.txt");

    /* ------------------------------------------------ while the window is open */
    static DispatcherTimer? watch; static bool on, busy; static EventWaitHandle? knock;
    public static string? Asked;
    [GeneratedRegex(@"^otium[a-z0-9-]*:/*notice/([0-9a-f]{12}|all)/?$")] private static partial Regex Address();
    /// The only thing an address may ask for is one of Otium's own messages.
    public static string? Known(string address) => Address().Match(address) is { Success: true } m ? m.Groups[1].Value : null;

    public static async void Begin()
    {
        var ui = MainWindow.Now.DispatcherQueue; knock = new(false, EventResetMode.AutoReset, "Otium-ask-" + Place.Port);
        ThreadPool.RegisterWaitForSingleObject(knock, (_, _) => ui.TryEnqueue(() => { try { var id = File.ReadAllText(Note); File.Delete(Note); if (Known($"otium:notice/{id}") is { } one) _ = Open(one); } catch (IOException) { } }), null, Timeout.Infinite, false);
        watch = new() { Interval = TimeSpan.FromMinutes(30) }; watch.Tick += (_, _) => _ = Check(); if (Asked is { } first) { Asked = null; _ = Open(first); }
        if (await Engine.Get("notices", Wire.Default.NoticeData) is not { Error: null } d) return; on = d.Tell.On; if (!on) return;
        Register(); if (d.Tell.Closed) _ = Always(true); watch.Start(); await Task.Delay(TimeSpan.FromSeconds(20)); await Check();
    }
    /// Look for news now, and show what there is. True: the engine answered.
    public static async Task<bool> Check()
    {
        if (busy || !on) return false; busy = true;
        try { if (await Engine.Post("notices", new Ask { Op = "check" }, Wire.Default.NoticeAnswer, true) is not { } a) return false; if (on) foreach (var n in a.Show) Show(n); _ = MainWindow.Now.Attention(); return true; }
        finally { busy = false; }
    }
    public static async Task Switch(bool to)
    {
        await Engine.Post("notices", new Ask { Op = "set", Key = "on", On = to }); on = to; if (to) { Register(); watch?.Start(); _ = Check(); return; }
        watch?.Stop(); await Engine.Post("notices", new Ask { Op = "set", Key = "closed", On = false }); await Always(false); Forget(); _ = MainWindow.Now.Attention();
    }
    public static async Task Open(string id)
    {
        if (id == "all") { MainWindow.Now.Notices(); return; }
        if (await Engine.Post("notices", new Ask { Op = "open", Id = id }, Wire.Default.NoticeAnswer) is { To: { } to }) MainWindow.Now.Follow(to); else MainWindow.Now.Notices(); _ = MainWindow.Now.Attention();
    }

    /* ------------------------------------------------ a second start */
    /// This one was started by a click on a message while the window is open: hand it over.
    public static void Pass()
    {
        if (Asked is null) return;
        try { File.WriteAllText(Note, Asked); if (EventWaitHandle.TryOpenExisting("Otium-ask-" + Place.Port, out var h)) using (h) h.Set(); } catch (IOException) { }
    }
    /// The window opens while Windows has Otium looking for news: that look ends, so that two engines never share one library.
    public static void Hush()
    {
        if (!Mutex.TryOpenExisting("Otium-news-" + Place.Port, out var m)) return; m.Dispose();
        if (EventWaitHandle.TryOpenExisting("Otium-news-stop-" + Place.Port, out var stop)) using (stop) stop.Set();
        for (var i = 0; i < 60 && Mutex.TryOpenExisting("Otium-news-" + Place.Port, out m); i++) { m.Dispose(); Thread.Sleep(50); } Thread.Sleep(250);
    }
    /// Without a window: start the engine, ask, show, and be gone.
    public static void Closed()
    {
        using var mine = new Mutex(true, "Otium-news-" + Place.Port, out var first); if (!first) return;
        using var stop = new EventWaitHandle(false, EventResetMode.AutoReset, "Otium-news-stop-" + Place.Port);
        if (Mutex.TryOpenExisting("Otium-" + Place.Port, out var window)) { window.Dispose(); return; }
        Environment.CurrentDirectory = Path.GetTempPath(); Environment.SetEnvironmentVariable("OTIUM_NEWS", "1");
        var work = Task.Run(async () =>
        {
            try { if (await Engine.Start() is null && await Engine.Post("notices", new Ask { Op = "check" }, Wire.Default.NoticeAnswer, true) is { } a) { foreach (var n in a.Show) Show(n); await Task.Delay(1500); } }
            catch (Exception e) { App.Log(e.ToString()); }
        });
        WaitHandle.WaitAny([stop, ((IAsyncResult)work).AsyncWaitHandle], TimeSpan.FromMinutes(6));
    }

    /* ------------------------------------------------ what Windows needs to know */
    static ToastNotifier Notifier() => Place.Store ? ToastNotificationManager.CreateToastNotifier() : ToastNotificationManager.CreateToastNotifier(Who);
    /// Switched off for this app, or for all, in the settings of Windows.
    public static bool Blocked { get { if (dry) return false; try { return Notifier().Setting != NotificationSetting.Enabled; } catch (Exception) { return false; } } }        // Windows knows nothing of an app that never sent one
    static void Register()
    {
        if (Place.Store || dry) return;                     // the Store package says all this in its manifest
        using (var k = Registry.CurrentUser.CreateSubKey(Classes + @"AppUserModelId\" + Who)) { k.SetValue("DisplayName", "Otium"); k.SetValue("IconUri", Path.Combine(AppContext.BaseDirectory, "Assets", "otium.png")); k.SetValue("IconBackgroundColor", "FF17151C"); }
        using (var k = Registry.CurrentUser.CreateSubKey(Classes + Word)) { k.SetValue("", "URL:Otium"); k.SetValue("URL Protocol", ""); using var c = k.CreateSubKey(@"shell\open\command"); c.SetValue("", $"\"{Exe}\" \"%1\""); }
    }
    static void Forget()
    {
        if (Place.Store || dry) return; try { ToastNotificationManager.History.Clear(Who); } catch (Exception) { }
        Registry.CurrentUser.DeleteSubKeyTree(Classes + @"AppUserModelId\" + Who, false); Registry.CurrentUser.DeleteSubKeyTree(Classes + Word, false);
    }
    static string Safe(string? s) => SecurityElement.Escape(new string([.. (s ?? "").Where(c => c >= ' ')])) ?? "";
    public static void Show(Notice n)
    {
        if (dry) { File.AppendAllText(Path.Combine(Place.Home, "told.txt"), $"{n.Id} | {n.Title} | {n.Text} | {(n.Hero ? "wide" : "cover")} {n.Picture}\n"); return; }
        try
        {
            var pic = n.Picture is { } p && File.Exists(p) ? $"<image placement=\"{(n.Hero ? "hero" : "appLogoOverride")}\" src=\"{Safe(new Uri(p).AbsoluteUri)}\"/>" : "";
            var doc = new XmlDocument(); doc.LoadXml($"<toast activationType=\"protocol\" launch=\"{Word}:notice/{Safe(n.Id)}\"><visual><binding template=\"ToastGeneric\"><text hint-maxLines=\"2\">{Safe(n.Title)}</text><text>{Safe(n.Text)}</text>{pic}</binding></visual></toast>");
            Notifier().Show(new ToastNotification(doc) { Tag = n.Id == "all" ? "all-" + n.Kind : n.Id, Group = "otium", ExpirationTime = DateTimeOffset.Now.AddDays(3) });
        }
        catch (Exception e) { App.Log("message: " + e.Message); }
    }

    /// Windows starts Otium every four hours for a moment. A task of this user, without special rights.
    public static async Task<bool> Always(bool to)
    {
        if (Place.Store) return false; if (dry) return true;
        if (!to) return await Schedule("/Delete", "/TN", Task_, "/F");
        var file = Path.Combine(Path.GetTempPath(), $"otium-task-{Environment.ProcessId}.xml");
        try
        {
            await File.WriteAllTextAsync(file, $"""
                <?xml version="1.0" encoding="UTF-16"?>
                <Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
                  <RegistrationInfo><Author>Otium</Author><Description>Looks for news while Otium is closed. Switch it off in Otium under Settings, Notifications.</Description></RegistrationInfo>
                  <Triggers><TimeTrigger><StartBoundary>{DateTime.Now.AddHours(1):yyyy-MM-ddTHH:mm:ss}</StartBoundary><Repetition><Interval>PT4H</Interval></Repetition></TimeTrigger></Triggers>
                  <Principals><Principal id="Author"><UserId>{Safe(Environment.UserDomainName + "\\" + Environment.UserName)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
                  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable><ExecutionTimeLimit>PT10M</ExecutionTimeLimit></Settings>
                  <Actions Context="Author"><Exec><Command>{Safe(Exe)}</Command><Arguments>--news</Arguments></Exec></Actions>
                </Task>
                """, System.Text.Encoding.Unicode);
            return await Schedule("/Create", "/TN", Task_, "/XML", file, "/F");
        }
        finally { try { File.Delete(file); } catch (IOException) { } }
    }
    static async Task<bool> Schedule(params string[] with)
    {
        var s = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "schtasks.exe")) { UseShellExecute = false, CreateNoWindow = true }; foreach (var w in with) s.ArgumentList.Add(w);
        try { using var p = Process.Start(s); if (p is null) return false; await p.WaitForExitAsync(); return p.ExitCode == 0; } catch (System.ComponentModel.Win32Exception) { return false; }
    }
}
