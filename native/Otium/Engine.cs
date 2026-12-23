using System.Diagnostics;
using System.Net.Http.Headers;
using System.Text.Json;
using System.Text.Json.Serialization.Metadata;

namespace Otium;

/// The part that syncs and suggests: a hidden helper process on this PC only. It closes with the window.
public static class Engine
{
    public static readonly int Port = int.TryParse(Place.Port, out var p) ? p : 8765;
    static readonly HttpClient Http = Client(90), Slow = Client(300);
    static HttpClient Client(int seconds) => new(new SocketsHttpHandler { UseProxy = false, MaxConnectionsPerServer = 20, PooledConnectionIdleTimeout = TimeSpan.FromSeconds(20) })
    { BaseAddress = new Uri($"http://127.0.0.1:{Port}/"), Timeout = TimeSpan.FromSeconds(seconds), DefaultRequestHeaders = { ConnectionClose = true } };

    public static async Task<string?> Start()
    {
        var state = await Probe();
        for (var i = 0; i < 90 && state == "other"; i++) { await Task.Delay(100); state = await Probe(); }     // the last window's engine is just finishing
        if (state == "ready") return null;
        if (state == "old") { StopOld(); await Task.Delay(400); }
        var home = AppContext.BaseDirectory;
        var dir = new[] { Path.Combine(home, "engine"), Environment.GetEnvironmentVariable("EH_ENGINE") ?? "", Up(home) }.FirstOrDefault(d => File.Exists(Path.Combine(d, "tracker.py")));
        if (dir is null) return "The engine folder is missing. Installing the app again fixes this.";
        var own = Path.Combine(dir, "python", "pythonw.exe");
        var start = new ProcessStartInfo(File.Exists(own) ? own : "pythonw.exe") { WorkingDirectory = dir, UseShellExecute = false, CreateNoWindow = true };
        foreach (var a in new[] { Path.Combine(dir, "tracker.py"), "--no-browser", "--parent", Environment.ProcessId.ToString() }) start.ArgumentList.Add(a);
        start.Environment["EH_PORT"] = Port.ToString(); if (Place.Store) { start.Environment["EH_HOME"] = Place.Home; start.Environment["OTIUM_STORE"] = "1"; }
        try { using var _ = Process.Start(start); }
        catch (Exception e) { return "The engine could not start: " + e.Message; }
        for (var i = 0; i < 300; i++) { await Task.Delay(40); if (await Probe() == "ready") return null; }
        return "The engine did not answer. Close the app and open it again.";
    }

    static string Up(string from)                       // running from the source folder: tracker.py is a few levels up
    {
        for (var d = new DirectoryInfo(from); d is not null; d = d.Parent) if (File.Exists(Path.Combine(d.FullName, "tracker.py"))) return d.FullName;
        return "";
    }

    static async Task<string> Probe()
    {
        // asking Windows which ports are open is instant; knocking on a closed one takes two seconds
        if (!System.Net.NetworkInformation.IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(l => l.Port == Port)) return "none";
        try
        {
            using var stop = new CancellationTokenSource(1500);
            using var r = await Http.GetAsync("api/state", stop.Token);
            return r.IsSuccessStatusCode ? "ready" : (int)r.StatusCode == 404 ? "old" : "other";
        }
        catch { return "none"; }
    }

    static void StopOld()                               // version 2 stays running in the background; two engines must not share one library
    {
        try
        {
            using var n = Process.Start(new ProcessStartInfo("netstat.exe", "-ano -p tcp") { RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true })!;
            foreach (var line in n.StandardOutput.ReadToEnd().Split('\n'))
            {
                var c = line.Split(' ', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
                if (c.Length < 5 || c[1] != $"127.0.0.1:{Port}" || c[2] != "0.0.0.0:0" || !int.TryParse(c[4], out var pid)) continue;
                using var old = Process.GetProcessById(pid);
                if (old.ProcessName.StartsWith("python", StringComparison.OrdinalIgnoreCase)) old.Kill();
            }
        }
        catch { }
    }

    public static async Task<T?> Get<T>(string path, JsonTypeInfo<T> type, CancellationToken stop = default) where T : class
    {
        try
        {
            using var r = await Http.GetAsync("api/" + path, HttpCompletionOption.ResponseHeadersRead, stop);
            using var s = await r.Content.ReadAsStreamAsync(stop);
            return await JsonSerializer.DeserializeAsync(s, type, stop);
        }
        catch { return null; }
    }

    public static Task<Answer?> Post(string path, Ask body) => Post(path, body, Wire.Default.Answer);
    /// `patient`: a question that has the engine ask a dozen sites first.
    public static async Task<T?> Post<T>(string path, Ask body, JsonTypeInfo<T> type, bool patient = false) where T : class
    {
        try
        {
            using var c = new ByteArrayContent(JsonSerializer.SerializeToUtf8Bytes(body, Wire.Default.Ask));
            c.Headers.ContentType = new MediaTypeHeaderValue("application/json");
            using var r = await (patient ? Slow : Http).PostAsync("api/" + path, c);
            using var s = await r.Content.ReadAsStreamAsync();
            return await JsonSerializer.DeserializeAsync(s, type);
        }
        catch { return null; }
    }

    /// Ask the engine to put a picture in its cache on disk. The bytes are not kept here.
    public static async Task<bool> Fetch(string url)
    {
        try
        {
            using var r = await Http.GetAsync("img?u=" + Uri.EscapeDataString(url), HttpCompletionOption.ResponseHeadersRead);
            if (r.IsSuccessStatusCode) await r.Content.CopyToAsync(Stream.Null);
            return r.IsSuccessStatusCode;
        }
        catch { return false; }
    }
}
