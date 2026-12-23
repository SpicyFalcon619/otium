using Microsoft.UI.Xaml;

namespace Otium;

public static class Program
{
    /// Three ways in: by hand, by a click on a message (`otium:notice/...`), and from Windows for a moment, only to look for news.
    [STAThread]
    static void Main(string[] args)
    {
        if (args is ["--news"]) { Tell.Closed(); return; }
        if (args is [var one]) Tell.Asked = Tell.Known(one);
        XamlGeneratedProgram.XamlGeneratedMain();
    }
}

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
        if (!Alone()) { Tell.Pass(); Environment.Exit(0); return; }
        Tell.Hush();
        Environment.CurrentDirectory = Path.GetTempPath();      // whatever is started from here must not stand in the app's folder: an update could not replace it
        try { window = new MainWindow(); if (Look.Test) { var h = WinRT.Interop.WindowNative.GetWindowHandle(window); SetWindowLongPtrW(h, -20, GetWindowLongPtrW(h, -20) | 0x08000000); window.AppWindow.Show(false); window.AppWindow.MoveInZOrderAtBottom(); } else window.Activate(); }         // a test copy stays behind what you are doing, and what you type never lands in it
        catch (Exception e) { Log(e.ToString()); throw; }
    }
    static Mutex? mine;
    /// One window at a time: starting it again brings the open one forward.
    static bool Alone()
    {
        mine = new Mutex(true, "Otium-" + Place.Port, out var first);
        if (first) return true;
        foreach (var p in System.Diagnostics.Process.GetProcessesByName("Otium"))
            using (p) if (p.Id != Environment.ProcessId && p.MainWindowHandle != 0) { if (IsIconic(p.MainWindowHandle)) ShowWindow(p.MainWindowHandle, 9); SetForegroundWindow(p.MainWindowHandle); return false; }
        return true;                                    // the other one is just closing
    }
    [System.Runtime.InteropServices.LibraryImport("user32.dll")][return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.Bool)] private static partial bool SetForegroundWindow(nint h);
    [System.Runtime.InteropServices.LibraryImport("user32.dll")][return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.Bool)] private static partial bool ShowWindow(nint h, int how);
    [System.Runtime.InteropServices.LibraryImport("user32.dll")][return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.Bool)] private static partial bool IsIconic(nint h);
    [System.Runtime.InteropServices.LibraryImport("user32.dll")] private static partial nint GetWindowLongPtrW(nint h, int which);
    [System.Runtime.InteropServices.LibraryImport("user32.dll")] private static partial nint SetWindowLongPtrW(nint h, int which, nint to);
    public static void Log(string? what)
    {
        try
        {
            var dir = Place.Home;
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "app.log"), $"{DateTime.Now:s} {what}\n");
        }
        catch { }
    }
}
