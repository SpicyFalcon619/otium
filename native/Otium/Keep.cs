namespace Otium;

/// What this window needs to know before the engine is there: where it stood and how large it was. One small file beside the library.
public static class Keep
{
    static string Dir => Environment.GetEnvironmentVariable("EH_HOME") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Otium");
    static string File_ => Path.Combine(Dir, "window.txt");
    static HashSet<string>? on;
    static HashSet<string> On { get { if (on is null) try { on = File.Exists(File_) ? [.. File.ReadAllLines(File_).Where(l => l != "")] : []; } catch (IOException) { on = []; } return on; } }
    static void Save() { try { Directory.CreateDirectory(Dir); File.WriteAllLines(File_, On); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { } }
    public static bool Read(string name) => On.Contains(name);
    public static void Write(string name, bool yes) { if (yes) On.Add(name); else On.Remove(name); Save(); }
    /// A line with numbers behind its name, like "place 100 80 1400 860".
    public static int[]? Numbers(string name)
    {
        var line = On.FirstOrDefault(l => l.StartsWith(name + " ")); if (line is null) return null; var all = new List<int>();
        foreach (var w in line.Split(' ').Skip(1)) if (int.TryParse(w, out var n)) all.Add(n); else return null; return [.. all];
    }
    public static void Numbers(string name, params int[] all) { On.RemoveWhere(l => l.StartsWith(name + " ")); On.Add($"{name} {string.Join(' ', all)}"); Save(); }
    public static string Folder(string name) { var d = Path.Combine(Dir, name); Directory.CreateDirectory(d); return d; }
}
