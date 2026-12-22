using Microsoft.UI.Xaml;

namespace Otium;

public partial class App : Application
{
    Window? window;
    public App()
    {
        AppDomain.CurrentDomain.UnhandledException += (_, e) => Log(e.ExceptionObject?.ToString());
        TaskScheduler.UnobservedTaskException += (_, e) => { Log(e.Exception.ToString()); e.SetObserved(); };
        UnhandledException += (_, e) => Log(e.Message + "\n" + e.Exception);
        InitializeComponent();
    }
    protected override void OnLaunched(LaunchActivatedEventArgs args)
    {
        if (!Alone()) { Environment.Exit(0); return; }
        Environment.CurrentDirectory = Path.GetTempPath();      // whatever is started from here must not stand in the app's folder: an update could not replace it
        try { window = new MainWindow(); window.Activate(); }
        catch (Exception e) { Log(e.ToString()); throw; }
    }
    static Mutex? mine;
    /// One window at a time: starting it again brings the open one forward.
    static bool Alone()
    {
        mine = new Mutex(true, "Otium-" + (Environment.GetEnvironmentVariable("EH_PORT") ?? "8765"), out var first);
        if (first) return true;
        foreach (var p in System.Diagnostics.Process.GetProcessesByName("Otium"))
            using (p) if (p.Id != Environment.ProcessId && p.MainWindowHandle != 0) { if (IsIconic(p.MainWindowHandle)) ShowWindow(p.MainWindowHandle, 9); SetForegroundWindow(p.MainWindowHandle); return false; }
        return true;                                    // the other one is just closing
    }
    [System.Runtime.InteropServices.LibraryImport("user32.dll")][return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.Bool)] private static partial bool SetForegroundWindow(nint h);
    [System.Runtime.InteropServices.LibraryImport("user32.dll")][return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.Bool)] private static partial bool ShowWindow(nint h, int how);
    [System.Runtime.InteropServices.LibraryImport("user32.dll")][return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.Bool)] private static partial bool IsIconic(nint h);
    static void Log(string? what)
    {
        try
        {
            var dir = Environment.GetEnvironmentVariable("EH_HOME") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Otium");
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "app.log"), $"{DateTime.Now:s} {what}\n");
        }
        catch { }
    }
}
