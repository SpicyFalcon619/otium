using System.Diagnostics;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32;

namespace Otium.Setup;

/// Installs, updates and removes Otium for the current person only. No administrator rights, no services, nothing outside its own folder
/// except a Start menu entry, a desktop shortcut if wanted, and the entry under Installed apps.
///
///   Setup.exe                      the window with its pages, then installs or updates
///   Setup.exe /S [/open]           the same without questions (for winget, scripts and the app's own updates); /open starts the app again
///   Uninstall.exe [/S]             removes the program; the library stays unless the box is ticked
///   Setup.exe --pack dir out ver   used while building: puts a folder into an installer
static unsafe class Program
{
    const string Name = "Otium", Exe = "Otium.exe", Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Otium";
    static readonly string Root = Environment.GetEnvironmentVariable("OTIUM_SETUP_ROOT") ?? "";          // tests install somewhere else and leave Windows alone
    static bool Test => Root != "";
    static string Local => Test ? Root : Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    /// Where it is, or will be: the folder chosen the first time counts for every update.
    static string Home { get => home ??= Known() ?? Path.Combine(Local, "Programs", Name); set => home = value; }
    static string? home;
    static string? Known()
    {
        if (Test) return null; using var k = Registry.CurrentUser.OpenSubKey(Key); return k?.GetValue("InstallLocation") is string at && Path.IsPathFullyQualified(at) && Path.GetFileName(at).Equals(Name, StringComparison.OrdinalIgnoreCase) && File.Exists(Path.Combine(at, Exe)) ? at : null;
    }
    static string Library => Test ? Path.Combine(Root, "Roaming", Name) : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), Name);
    static string StartMenu => Test ? Path.Combine(Root, "Start") : Environment.GetFolderPath(Environment.SpecialFolder.Programs);
    static string Desktop => Test ? Path.Combine(Root, "Desktop") : Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
    static string Me => Environment.ProcessPath!;

    [STAThread]
    static int Main(string[] args)
    {
        var quiet = args.Any(a => a.Equals("/S", StringComparison.OrdinalIgnoreCase) || a.Equals("/quiet", StringComparison.OrdinalIgnoreCase));
        try
        {
            if (args is ["--pack", var dir, var to, var ver]) return Pack(dir, to, ver);
            if (args is ["--remove", var where, ..]) return Remove(where, args.Contains("--library"), quiet);
            if (Path.GetFileName(Me).StartsWith("Uninstall", StringComparison.OrdinalIgnoreCase)) return AskRemove(quiet);
            return Install(quiet, args.Any(a => a.Equals("/open", StringComparison.OrdinalIgnoreCase)));
        }
        catch (Exception e)
        {
            if (quiet) Leave_Word(Why(e));
            if (quiet && args.Any(a => a.Equals("/open", StringComparison.OrdinalIgnoreCase)) && File.Exists(Path.Combine(Home, Exe))) Process.Start(new ProcessStartInfo(Path.Combine(Home, Exe)) { UseShellExecute = true })?.Dispose();      // the old version still works
            if (!quiet) Box.Tell(Name, "That did not work", Why(e) + "\n\nNothing was changed. If Otium is open, close it and try again.", true);
            return 1;
        }
    }

    // ------------------------------------------------------------ the package: everything after the end of the program itself
    static int Pack(string dir, string to, string version)
    {
        File.Copy(Me, to, true);
        var files = Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories).OrderBy(Path.GetExtension, StringComparer.Ordinal).ThenBy(x => x, StringComparer.Ordinal).ToList();      // like next to like compresses best
        var parts = new List<List<string>> { new() }; long size = 0;                    // about eight megabytes each, so every core has something to do
        foreach (var x in files) { if (size > 8_000_000) { parts.Add([]); size = 0; } parts[^1].Add(x); size += new FileInfo(x).Length; }
        var small = new byte[parts.Count][];
        Parallel.For(0, parts.Count, i =>
        {
            using var m = new MemoryStream();
            using (var z = new BrotliStream(m, new BrotliCompressionOptions { Quality = 11 })) using (var w = new BinaryWriter(z, Encoding.UTF8))
                foreach (var x in parts[i]) { var b = File.ReadAllBytes(x); w.Write(Path.GetRelativePath(dir, x)); w.Write(b.Length); w.Write(b); }
            small[i] = m.ToArray();
        });
        using var f = new BinaryWriter(new FileStream(to, FileMode.Append), Encoding.UTF8);
        f.Write(Encoding.ASCII.GetBytes("OTPACK1\n")); f.Write(version); f.Write(files.Sum(x => new FileInfo(x).Length)); f.Write(parts.Count);
        for (var i = 0; i < parts.Count; i++) { f.Write(parts[i].Count); f.Write(small[i].Length); f.Write(small[i]); }
        return 0;
    }
    static long EndOfProgram(FileStream f)              // a signature is added behind the package, so its place is read from the program's own header
    {
        var r = new BinaryReader(f); f.Position = 0x3C; long pe = r.ReadInt32(); f.Position = pe + 6; int sections = r.ReadUInt16(); f.Position = pe + 20; int opt = r.ReadUInt16(); long end = 0;
        for (var i = 0; i < sections; i++) { f.Position = pe + 24 + opt + i * 40 + 16; long size = r.ReadUInt32(), at = r.ReadUInt32(); end = Math.Max(end, at + size); }
        return end;
    }
    static BinaryReader? Open(out string version, out long total, out int count)
    {
        version = ""; total = 0; count = 0;
        var f = new FileStream(Me, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16); f.Position = EndOfProgram(f);
        var mark = new byte[8]; if (f.Read(mark) != 8 || Encoding.ASCII.GetString(mark) != "OTPACK1\n") { f.Dispose(); return null; }
        var r = new BinaryReader(f, Encoding.UTF8); version = r.ReadString(); total = r.ReadInt64(); count = r.ReadInt32(); return r;
    }

    // ------------------------------------------------------------ installing
    /// Nobody sees a quiet update fail, so the app finds a line about it next to the download and tells it.
    static void Leave_Word(string why)
    {
        try { var dir = Path.GetDirectoryName(Me)!; if (File.Exists(Path.Combine(dir, "ready.json"))) File.WriteAllText(Path.Combine(dir, "problem.txt"), why); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
    /// The small build carries no texts for Windows' own errors, only their names, and those help nobody.
    static string Why(Exception e) => (e.HResult & 0xFFFF, e.Message.Contains(' ')) switch
    {
        (32 or 33, _) => "Another program is using one of Otium's files.",
        (5, _) when e is IOException or UnauthorizedAccessException => "Windows did not allow Otium's files to be replaced. Another program may be using them.",
        (39 or 112, _) => "There is not enough room on the disk.",
        (_, true) => e.Message,
        _ => $"Windows reported error {e.HResult:X8}."
    };
    static int Install(bool quiet, bool open)
    {
        // The Start menu opens the app inside its own folder, and whatever the app starts begins there too. Windows moves no folder that a program stands in,
        // so an installer that stayed there would block itself.
        Environment.CurrentDirectory = Path.GetTempPath();
        string version; long total; using (Open(out version, out total, out _) ?? throw new Exception("This installer is not complete. Download it again.")) { }
        if (Environment.OSVersion.Version.Build < 19041) throw new Exception("Otium needs Windows 10 version 2004 or newer.");
        var was = File.Exists(Path.Combine(Home, Exe)) ? FileVersionInfo.GetVersionInfo(Path.Combine(Home, Exe)).ProductVersion?.Split('+')[0] ?? "?" : null;
        void Work(bool desktop, Action<int, string> at)
        {
            using var pack = Open(out _, out _, out var count)!; try { Unpack(pack, count, total, at); } catch { try { Clear(Home + ".new"); } catch { } throw; }       // nothing half done stays behind
            at(98, "Making shortcuts..."); Register(version, total, desktop);
        }
        if (quiet) { Work(false, (_, _) => { }); if (open || closed) Start(); return 0; }       // someone was using it, or asked to be back
        var plan = new Wizard.Plan { Version = version, Was = was, Size = total, Home = Home, Test = Test, Into = Into, Check = Check, Why = Why, Work = (p, at) => { Home = p.Home; Work(p.Desktop && p.Was is null, at); } };
        if (!Wizard.Run(plan)) return 2; if (plan.Open) Start(); return 0;
    }
    static void Start() => Process.Start(new ProcessStartInfo(Path.Combine(Home, Exe)) { UseShellExecute = true })?.Dispose();
    /// The program always has a folder of its own: it is replaced as a whole with every update, and nothing else may be in it.
    static string Into(string path) { path = path.Trim().Trim('"').TrimEnd('\\', '/'); return path == "" || Path.GetFileName(path).Equals(Name, StringComparison.OrdinalIgnoreCase) ? path : Path.Combine(path + (path.EndsWith(':') ? "\\" : ""), Name); }
    static string? Check(string path)
    {
        try
        {
            if (!Path.IsPathFullyQualified(path) || path.StartsWith(@"\\", StringComparison.Ordinal)) return "Choose a folder on one of this computer's drives, such as C:\\Apps.";
            path = Path.GetFullPath(path); if (path.Equals(Path.GetFullPath(Library), StringComparison.OrdinalIgnoreCase)) return "Your library is kept in that folder. The program needs another one.";
            if (Directory.Exists(path) && !File.Exists(Path.Combine(path, Exe)) && Directory.EnumerateFileSystemEntries(path).Any()) return $"There is already something else in {path}. Choose another folder.";
            var drive = new DriveInfo(Path.GetPathRoot(path)!); if (drive.DriveType is DriveType.Network or DriveType.CDRom || !drive.IsReady) return "Choose a folder on one of this computer's own drives."; if (drive.AvailableFreeSpace < 300_000_000) return "There is not enough room on that drive.";
            var above = path; while (!Directory.Exists(above)) above = Path.GetDirectoryName(above)!; var probe = Path.Combine(above, $"otium-{Environment.ProcessId}.tmp"); File.WriteAllText(probe, ""); File.Delete(probe); return null;
        }
        catch (UnauthorizedAccessException) { return "Only an administrator can put files there. Choose a folder of your own, or keep the one Setup suggests."; }
        catch (Exception e) when (e is IOException or ArgumentException or NotSupportedException) { return "That is not a folder Windows can use. Choose another one."; }
    }
    static void Unpack(BinaryReader pack, int count, long total, Action<int, string> at)
    {
        // Written next to the old one and swapped at the very end, so a stop half way leaves the old version working.
        string next = Path.GetFullPath(Home + ".new"), old = Path.GetFullPath(Home + ".old"); Clear(next); Clear(old); Directory.CreateDirectory(next); long done = 0;
        for (var part = 0; part < count; part++)
        {
            var files = pack.ReadInt32(); var bytes = pack.ReadBytes(pack.ReadInt32());
            using var r = new BinaryReader(new BrotliStream(new MemoryStream(bytes), CompressionMode.Decompress), Encoding.UTF8);
            for (var i = 0; i < files; i++)
            {
                var name = r.ReadString(); var left = r.ReadInt32(); var path = Path.GetFullPath(Path.Combine(next, name));
                if (!path.StartsWith(next + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)) throw new Exception("This installer is damaged.");
                Directory.CreateDirectory(Path.GetDirectoryName(path)!);
                using var f = new FileStream(path, FileMode.Create); var b = new byte[1 << 16];
                while (left > 0) { var n = r.Read(b, 0, Math.Min(left, b.Length)); if (n <= 0) throw new Exception("This installer is not complete. Download it again."); f.Write(b, 0, n); left -= n; done += n; at((int)(done * 96 / total), name.StartsWith("engine", StringComparison.OrdinalIgnoreCase) ? "Copying the engine..." : "Copying the program..."); }
            }
        }
        File.WriteAllBytes(Path.Combine(next, "Uninstall.exe"), Program_Only());
        at(96, "Putting it in place..."); CloseApp(Home);
        if (Directory.Exists(Home)) Shift(Home, old);
        try { Shift(next, Home); }
        catch { if (Directory.Exists(old) && !File.Exists(Path.Combine(Home, Exe))) Shift(old, Home); throw; }
        try { Clear(old); } catch { }                   // a file still in use goes with the next update
    }
    static byte[] Program_Only() { using var f = new FileStream(Me, FileMode.Open, FileAccess.Read, FileShare.Read); var n = EndOfProgram(f); f.Position = 0; var b = new byte[n]; f.ReadExactly(b); return b; }
    static void Clear(string dir)
    {
        if (!Directory.Exists(dir)) return;
        if (!Path.GetFileName(dir).StartsWith(Name, StringComparison.Ordinal)) throw new Exception("Refusing to delete " + dir);
        Retry(() => Directory.Delete(dir, true));
    }
    static void Retry(Action a, int times = 24) { for (var i = 0; ; i++) try { a(); return; } catch (Exception) when (i < times) { Thread.Sleep(250); } }
    /// Moves a folder. When some other program stands in it (a browser or a terminal opened from the app), what is inside moves instead, all of it or nothing.
    static void Shift(string from, string to)
    {
        if (!Directory.Exists(to)) try { Retry(() => Directory.Move(from, to), 6); return; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        Directory.CreateDirectory(to); var moved = new List<string>();
        try { foreach (var x in Directory.GetFileSystemEntries(from)) { var name = Path.GetFileName(x); Retry(() => Directory.Move(x, Path.Combine(to, name))); moved.Add(name); } }
        catch { foreach (var name in moved) Directory.Move(Path.Combine(to, name), Path.Combine(from, name)); throw; }
        try { Directory.Delete(from); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
    static bool closed;                                 // a window was open and had to go
    static void CloseApp(string home)
    {
        foreach (var name in new[] { "Otium", "pythonw" })
            foreach (var p in Process.GetProcessesByName(name))
                using (p)
                    try
                    {
                        if (p.MainModule?.FileName.StartsWith(home + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) != true) continue;
                        if (name == "Otium") { if (p.CloseMainWindow()) closed = true; if (p.WaitForExit(6000)) continue; }
                        else if (p.WaitForExit(9000)) continue;                 // the helper leaves by itself once the last change is saved
                        p.Kill(); p.WaitForExit(3000);
                    }
                    catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { }
    }
    static void Register(string version, long total, bool desktop)
    {
        var exe = Path.Combine(Home, Exe);
        Directory.CreateDirectory(StartMenu); Shortcut.Write(Path.Combine(StartMenu, Name + ".lnk"), exe, Home);
        if (desktop) { Directory.CreateDirectory(Desktop); Shortcut.Write(Path.Combine(Desktop, Name + ".lnk"), exe, Home); }
        if (Test) return;
        using var k = Registry.CurrentUser.CreateSubKey(Key); var un = Path.Combine(Home, "Uninstall.exe");
        k.SetValue("DisplayName", Name); k.SetValue("DisplayVersion", version); k.SetValue("Publisher", "Ahmad Maruf Hossain"); k.SetValue("DisplayIcon", exe); k.SetValue("InstallLocation", Home);
        k.SetValue("UninstallString", $"\"{un}\""); k.SetValue("QuietUninstallString", $"\"{un}\" /S"); k.SetValue("URLInfoAbout", "https://github.com/SpicyFalcon619/otium");
        k.SetValue("EstimatedSize", (int)(total / 1024), RegistryValueKind.DWord); k.SetValue("NoModify", 1, RegistryValueKind.DWord); k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
    }

    // ------------------------------------------------------------ removing
    static int AskRemove(bool quiet)
    {
        var home = Path.GetDirectoryName(Me)!; var all = false;
        if (!File.Exists(Path.Combine(home, Exe))) throw new Exception("Otium is not in this folder.");
        if (!quiet && !Box.Ask(Name, $"Remove {Name}?", "Your lists on Simkl, Steam and every other site stay as they are.\n\nYour library, ratings and notes on this PC stay too, in case you come back.", "Remove", "Also delete my library, ratings and settings from this PC", ref all)) return 2;
        // A program cannot delete itself while it runs, so a copy in the temporary folder finishes the job.
        var copy = Path.Combine(Path.GetTempPath(), $"Otium-remove-{Environment.ProcessId}.exe"); File.Copy(Me, copy, true);
        var s = new ProcessStartInfo(copy) { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() }; s.ArgumentList.Add("--remove"); s.ArgumentList.Add(home); if (all) s.ArgumentList.Add("--library"); if (quiet) s.ArgumentList.Add("/S");
        Process.Start(s)?.Dispose(); return 0;
    }
    static int Remove(string home, bool library, bool quiet)
    {
        home = Path.GetFullPath(home);
        if (Path.GetFileName(home) != Name || !File.Exists(Path.Combine(home, Exe))) throw new Exception("Refusing to delete " + home);
        CloseApp(home); Clear(home); Clear(home + ".new"); Clear(home + ".old");
        foreach (var at in new[] { StartMenu, Desktop }) File.Delete(Path.Combine(at, Name + ".lnk"));
        if (library && Directory.Exists(Library)) Directory.Delete(Library, true);
        if (!Test) { Registry.CurrentUser.DeleteSubKeyTree(Key, false); Unnotice(); }
        MoveFileExW(Me, null, 4);                       // Windows clears this copy at the next start
        if (!quiet) Box.Tell(Name, $"{Name} is removed", library ? "Your library on this PC is deleted too." : "Your library is still here if you install it again.", false);
        return 0;
    }
    /// What the app told Windows when its notifications were switched on (native/Otium/Tell.cs).
    static void Unnotice()
    {
        foreach (var k in new[] { @"Software\Classes\AppUserModelId\SpicyFalcon619.Otium", @"Software\Classes\otium" }) Registry.CurrentUser.DeleteSubKeyTree(k, false);
        var s = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "schtasks.exe")) { UseShellExecute = false, CreateNoWindow = true }; foreach (var w in new[] { "/Delete", "/TN", "Otium news", "/F" }) s.ArgumentList.Add(w);
        try { using var p = Process.Start(s); p?.WaitForExit(5000); } catch (System.ComponentModel.Win32Exception) { }
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern int MoveFileExW(string from, string? to, int how);
}
