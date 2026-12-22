namespace Otium;

/// Small choices of this window that no other part needs to know, in one small file beside the library.
public static class Keep
{
    static string Dir => Environment.GetEnvironmentVariable("EH_HOME") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Otium");
    static string File_ => Path.Combine(Dir, "window.txt");
    static HashSet<string>? on;
    static HashSet<string> On { get { if (on is null) try { on = File.Exists(File_) ? [.. File.ReadAllLines(File_).Where(l => l != "")] : []; } catch (IOException) { on = []; } return on; } }
    public static bool Read(string name) => On.Contains(name);
    public static void Write(string name, bool yes) { if (yes) On.Add(name); else On.Remove(name); try { Directory.CreateDirectory(Dir); File.WriteAllLines(File_, On); } catch (IOException) { } }
    public static string Folder(string name) { var d = Path.Combine(Dir, name); Directory.CreateDirectory(d); return d; }
}
