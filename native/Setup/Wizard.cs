using System.Runtime.InteropServices;

namespace Otium.Setup;

/// The setup window everybody knows: a page at a time, with Back, Next and Cancel. Plain Windows controls, so the keyboard and screen readers work by themselves.
static unsafe partial class Wizard
{
    // ------------------------------------------------------------ what the pages need to know and what they answer
    public sealed class Plan
    {
        public required string Version; public string? Was; public required long Size; public required string Home; public required bool Test;
        /// Says what is wrong with a folder, or nothing.
        public required Func<string, string?> Check; public required Func<string, string> Into; public required Action<Plan, Action<int, string>> Work; public required Func<Exception, string> Why;
        public bool Desktop = true, Open = true, Done;
    }
    enum Page { Welcome, Licence, Folder, Icons, Work, Done, Failed }

    static Plan p = null!; static nint win, bold, title, text; static double k = 1; static Page page; static readonly List<nint> shown = []; static nint back, next, cancel, side, corner, white;
    static nint agree, folder, desktop, open, bar, doing; static volatile int at; static volatile string doingNow = ""; static volatile Exception? failed; static volatile bool over; static bool agreed;
    static int S(double v) => (int)Math.Round(v * k);
    const int W = 600, H = 436, Foot = 58, Head = 66, SideW = 190;

    /// True when it was installed.
    public static bool Run(Plan plan)
    {
        p = plan; k = GetDpiForSystem() / 96.0; OleInitialize(0); var start = new GdiIn { Version = 1 }; nint gdi; GdiplusStartup(&gdi, &start, null); side = Picture("side.png"); corner = Picture("corner.png"); white = GetStockObject(0);
        text = Font(9, 400); bold = Font(9, 700); title = Font(14, 600); var self = GetModuleHandleW(null);
        fixed (char* name = "OtiumSetup", caption = "Otium Setup")
        {
            var c = new Class { Size = (uint)sizeof(Class), Proc = &Proc, Instance = self, Icon = LoadIconW(self, 32512), IconSmall = LoadIconW(self, 32512), Cursor = LoadCursorW(0, 32512), Back = white, Name = name }; RegisterClassExW(&c);
            const uint style = 0x00CA0000; var r = new Rect { R = S(W), B = S(H) }; AdjustWindowRectEx(&r, style, 0, 0); int w = r.R - r.L, h = r.B - r.T; win = CreateWindowExW(0, name, caption, style | 0x02000000, (GetSystemMetrics(0) - w) / 2, (GetSystemMetrics(1) - h) / 2, w, h, 0, 0, self, 0);
        }
        back = Make("BUTTON", "< &Back", 0x50010000, W - 290, H - 42, 84, 27, 3, text); next = Make("BUTTON", "&Next >", 0x50010001, W - 204, H - 42, 84, 27, 1, text); cancel = Make("BUTTON", "Cancel", 0x50010000, W - 106, H - 42, 84, 27, 2, text);
        Go(Page.Welcome); if (p.Test) { SetWindowPos(win, 1, 0, 0, 0, 0, 0x53); } else { ShowWindow(win, 5); SetForegroundWindow(win); }
        Msg m; while (GetMessageW(&m, 0, 0, 0) > 0) { if (IsDialogMessageW(win, &m) != 0) continue; TranslateMessage(&m); DispatchMessageW(&m); }
        return p.Done;
    }

    // ------------------------------------------------------------ the pages
    static bool Outside(Page x) => x is Page.Welcome or Page.Done or Page.Failed;
    static void Go(Page to)
    {
        page = to; foreach (var h in shown) DestroyWindow(h); shown.Clear(); var update = p.Was is not null; string go = "&Next >", stop = "Cancel"; bool prior = false, on = true;
        const int L = SideW + 26, Wide = W - SideW - 50; nint focus = next;
        switch (to)
        {
            case Page.Welcome:
                var same = p.Was == p.Version; Say(same ? "Install Otium again" : update ? $"Update Otium to {p.Version}" : "Welcome to Otium", title, L, 24, Wide, 32);
                Say(update ? (same ? $"Version {p.Was} is already on this computer. Setup can install it again, which repairs missing or damaged files." : $"This computer has version {p.Was}. Setup will replace it with version {p.Version}.") + "\n\nYour library and settings stay as they are: every rating, note and list.\n\nIf Otium is open, it is closed first."
                    : $"Setup will install version {p.Version} on this computer.\n\nYour films, series, anime, games, manga, books and music in one place. Your library stays on this computer, unless you switch on online sync.\n\nIt is installed for you only, so no administrator rights are needed.\n\nClick Next to continue, or Cancel to leave Setup.", text, L, 68, Wide, 250); if (update) go = same ? "&Install" : "&Update"; break;
            case Page.Licence:
                var area = Add("EDIT", Resource("LICENSE").Replace("\r", "").Replace("\n", "\r\n"), 0x50210844, 22, Head + 16, W - 44, 214, 0, text, 0x200); SendMessageW(area, 0xB1, 0, 0);
                agree = Add("BUTTON", "I &accept the licence", 0x50030009, 22, Head + 242, W - 44, 22, 20, text); var no = Add("BUTTON", "I &do not accept the licence", 0x50000009, 22, Head + 266, W - 44, 22, 21, text); SendMessageW(agreed ? agree : no, 0xF1, 1, 0); prior = true; on = agreed; focus = agreed ? next : no; break;
            case Page.Folder:
                Say("Setup will install Otium into this folder. To choose another one, click Browse.", text, 22, Head + 20, W - 44, 40); folder = Add("EDIT", p.Home, 0x50010080, 22, Head + 62, W - 150, 25, 22, text, 0x200); Add("BUTTON", "B&rowse...", 0x50010000, W - 118, Head + 61, 96, 27, 23, text);
                Say($"It takes {p.Size / 1_000_000} MB. Your library is kept apart from the program, so updates never touch it.", text, 22, Head + 108, W - 44, 40); prior = true; break;
            case Page.Icons:
                Say("Where would you like to find Otium?", text, 22, Head + 20, W - 44, 22); var menu = Add("BUTTON", "In the Start menu", 0x58000002, 22, Head + 50, W - 44, 24, 0, text); SendMessageW(menu, 0xF1, 1, 0);
                desktop = Add("BUTTON", "On the &desktop too", 0x50010003, 22, Head + 78, W - 44, 24, 24, text); SendMessageW(desktop, 0xF1, p.Desktop ? 1 : 0, 0); Say("Setup is ready. Click Install to begin, or Back to change something.", text, 22, Head + 124, W - 44, 40); prior = true; go = "&Install"; break;
            case Page.Work:
                doing = Say(update ? "Closing Otium and getting ready..." : "Getting ready...", text, 22, Head + 24, W - 44, 22); bar = Add("msctls_progress32", "", 0x50000000, 22, Head + 50, W - 44, 20, 0, text); on = false; focus = 0;
                over = false; failed = null; at = 0; doingNow = ""; new Thread(() => { try { p.Work(p, (n, what) => { at = n; doingNow = what; }); } catch (Exception e) { failed = e; } over = true; }).Start(); SetTimer(win, 1, 60, 0); break;
            case Page.Done:
                Say(update ? p.Was == p.Version ? "Otium is installed again" : "Otium is up to date" : "Otium is ready", title, L, 24, Wide, 32); Say(update ? $"You have version {p.Version} now. Settings, Updates says what is new in it." : "You will find it in the Start menu.\n\nNew versions arrive by themselves. You can switch that off in Settings, Updates.", text, L, 68, Wide, 110);
                open = Add("BUTTON", "&Open Otium now", 0x50010003, L, 176, Wide, 24, 25, text); SendMessageW(open, 0xF1, p.Open ? 1 : 0, 0); go = "&Finish"; break;
            case Page.Failed:
                Say("That did not work", title, L, 24, Wide, 32); Say(p.Why(failed!) + "\n\nNothing was changed" + (update ? ", the version you had still works" : "") + ". Close what is in the way and try again.", text, L, 68, Wide, 200); go = "&Try again"; stop = "Close"; break;
        }
        SetWindowTextW(next, go); SetWindowTextW(cancel, stop); ShowWindow(back, prior ? 5 : 0); ShowWindow(cancel, to == Page.Done ? 0 : 5); EnableWindow(next, on ? 1 : 0); EnableWindow(cancel, to == Page.Work ? 0 : 1); InvalidateRect(win, null, 1); if (focus != 0 && !p.Test) SetFocus(focus);
        SendMessageW(next, 0xF4, 1, 1);
    }
    static (string, string) Heading => page switch
    {
        Page.Licence => ("Licence", "Please read this before you install Otium."), Page.Folder => ("Where to install it", "Choose the folder for the program."), Page.Icons => ("Shortcuts", "Choose how you want to start Otium."),
        _ => (p.Was is not null ? "Updating" : "Installing", "This takes a few seconds."),
    };
    static void Next()
    {
        switch (page)
        {
            case Page.Welcome: Go(p.Was is not null ? Page.Work : Page.Licence); break;
            case Page.Licence: Go(Page.Folder); break;
            case Page.Folder: var to = p.Into(Text(folder)); if (p.Check(to) is { } wrong) { Box.Tell("Otium Setup", "That folder cannot be used", wrong, true); SetFocus(folder); break; } p.Home = Path.GetFullPath(to); Go(Page.Icons); break;
            case Page.Icons: p.Desktop = SendMessageW(desktop, 0xF0, 0, 0) == 1; Go(Page.Work); break;
            case Page.Done: p.Open = SendMessageW(open, 0xF0, 0, 0) == 1; DestroyWindow(win); break;
            case Page.Failed: Go(Page.Work); break;
        }
    }
    static void Leave()
    {
        if (page == Page.Work) return; if (page is Page.Done or Page.Failed) { p.Open = false; DestroyWindow(win); return; }
        fixed (char* t = "Otium Setup", m = p.Was is null ? "Otium is not installed yet. Leave Setup?" : "The update is not done yet. Leave Setup?") if (MessageBoxW(win, m, t, 0x24) == 6) DestroyWindow(win);
    }
    static void Browse()
    {
        char* name = stackalloc char[260]; fixed (char* t = "Choose the folder that Otium goes into.")
        {
            var b = new Folder { Owner = win, Name = name, Title = t, Flags = 0x41 }; var id = SHBrowseForFolderW(&b); if (id == 0) return; char* path = stackalloc char[1024]; if (SHGetPathFromIDListW(id, path) != 0) SetWindowTextW(folder, p.Into(new string(path))); CoTaskMemFree(id);
        }
    }

    // ------------------------------------------------------------ the window
    [UnmanagedCallersOnly]
    static nint Proc(nint h, uint m, nint w, nint l)
    {
        switch (m)
        {
            case 0x0111:
                // Windows sends 1 for Enter and 2 for Esc, so those are the numbers of Next and Cancel.
                switch ((int)(w & 0xFFFF)) { case 1: if (page != Page.Licence || agreed) Next(); break; case 2: Leave(); break; case 3: Go(page switch { Page.Licence => Page.Welcome, Page.Folder => Page.Licence, _ => Page.Folder }); break; case 20: agreed = true; EnableWindow(next, 1); break; case 21: agreed = false; EnableWindow(next, 0); break; case 23: Browse(); break; }
                return 0;
            case 0x0010: Leave(); return 0;
            case 0x0002: PostQuitMessage(0); return 0;
            case 0x0113:
                SendMessageW(bar, 0x402, at, 0); if (doingNow != "") SetWindowTextW(doing, doingNow); if (!over) return 0; KillTimer(h, 1); p.Done = failed is null; Go(failed is null ? Page.Done : Page.Failed); return 0;
            case 0x0138: SetBkMode(w, 1); return white;
            case 0x000F: Draw(h); return 0;
        }
        return DefWindowProcW(h, m, w, l);
    }
    static void Draw(nint h)
    {
        Paint ps; var dc = BeginPaint(h, &ps); var strip = new Rect { T = S(H - Foot), R = S(W), B = S(H) }; var grey = CreateSolidBrush(0xF3F3F3); FillRect(dc, &strip, grey); DeleteObject(grey); void Line(int y) { var r = new Rect { T = S(y), R = S(W), B = S(y) + 1 }; var b = CreateSolidBrush(0xDDDDDD); FillRect(dc, &r, b); DeleteObject(b); }
        Line(H - Foot); if (Outside(page)) Image(dc, side, 0, 0, SideW, H - Foot);
        else
        {
            Image(dc, corner, W - 62, 11, 44, 44); Line(Head); var (one, two) = Heading; SetBkMode(dc, 1); Write(one, bold, 22, 14); Write(two, text, 34, 34);
            void Write(string s, nint f, int x, int y) { var old = SelectObject(dc, f); fixed (char* c = s) TextOutW(dc, S(x), S(y), c, s.Length); SelectObject(dc, old); }
        }
        EndPaint(h, &ps);
    }
    static void Image(nint dc, nint img, int x, int y, int w, int h) { if (img == 0) return; nint g; if (GdipCreateFromHDC(dc, &g) != 0) return; GdipSetInterpolationMode(g, 7); GdipSetPixelOffsetMode(g, 4); GdipDrawImageRectI(g, img, S(x), S(y), S(w), S(h)); GdipDeleteGraphics(g); }

    static nint Make(string kind, string says, uint style, int x, int y, int w, int h, int id, nint font, uint ex = 0) { fixed (char* c = kind, t = says) { var el = CreateWindowExW(ex, c, t, style, S(x), S(y), S(w), S(h), win, id, GetModuleHandleW(null), 0); SendMessageW(el, 0x30, font, 1); return el; } }
    static nint Add(string kind, string says, uint style, int x, int y, int w, int h, int id, nint font, uint ex = 0) { var el = Make(kind, says, style, x, y, w, h, id, font, ex); shown.Add(el); return el; }
    static nint Say(string says, nint font, int x, int y, int w, int h) => Add("STATIC", says, 0x50000080, x, y, w, h, 0, font);
    static string Text(nint h) { char* b = stackalloc char[1024]; return new string(b, 0, GetWindowTextW(h, b, 1024)); }
    static nint Font(int points, int weight) { fixed (char* n = "Segoe UI") return CreateFontW(-(int)Math.Round(points * k * 96 / 72), 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, n); }
    static byte[] Bytes(string name) { using var s = typeof(Wizard).Assembly.GetManifestResourceStream(name) ?? throw new Exception("This installer is not complete. Download it again."); var b = new byte[s.Length]; s.ReadExactly(b); return b; }
    static string Resource(string name) => System.Text.Encoding.UTF8.GetString(Bytes(name)).TrimStart('\uFEFF');
    static nint Picture(string name) { var b = Bytes(name); fixed (byte* at = b) { var s = SHCreateMemStream(at, (uint)b.Length); nint img = 0; if (s != 0) GdipCreateBitmapFromStream(s, &img); return img; } }

    // ------------------------------------------------------------ Windows
    [StructLayout(LayoutKind.Sequential)] struct Rect { public int L, T, R, B; }
    [StructLayout(LayoutKind.Sequential)] struct Msg { public nint H; public uint M; public nint W, L; public uint Time; public int X, Y, More; }
    [StructLayout(LayoutKind.Sequential)] struct Paint { public nint Dc; public int Erase; public Rect Area; public int A, B; public fixed byte More[32]; }
    [StructLayout(LayoutKind.Sequential)] struct Class { public uint Size, Style; public delegate* unmanaged<nint, uint, nint, nint, nint> Proc; public int A, B; public nint Instance, Icon, Cursor, Back; public char* Menu, Name; public nint IconSmall; }
    [StructLayout(LayoutKind.Sequential)] struct Folder { public nint Owner, Root; public char* Name, Title; public uint Flags; public nint Call, Data; public int Image; }
    [StructLayout(LayoutKind.Sequential)] struct GdiIn { public uint Version; public nint Call; public int A, B; }
    [LibraryImport("user32.dll")] private static partial uint GetDpiForSystem();
    [LibraryImport("user32.dll")] private static partial int GetSystemMetrics(int i);
    [LibraryImport("user32.dll")] private static partial ushort RegisterClassExW(Class* c);
    [LibraryImport("user32.dll")] private static partial nint CreateWindowExW(uint ex, char* c, char* t, uint style, int x, int y, int w, int h, nint parent, nint id, nint inst, nint data);
    [LibraryImport("user32.dll")] private static partial nint DefWindowProcW(nint h, uint m, nint w, nint l);
    [LibraryImport("user32.dll")] private static partial int DestroyWindow(nint h);
    [LibraryImport("user32.dll")] private static partial int ShowWindow(nint h, int how);
    [LibraryImport("user32.dll")] private static partial int SetForegroundWindow(nint h);
    [LibraryImport("user32.dll")] private static partial int SetWindowPos(nint h, nint after, int x, int y, int w, int t, uint f);
    [LibraryImport("user32.dll")] private static partial int AdjustWindowRectEx(Rect* r, uint style, int menu, uint ex);
    [LibraryImport("user32.dll")] private static partial int EnableWindow(nint h, int on);
    [LibraryImport("user32.dll")] private static partial nint SetFocus(nint h);
    [LibraryImport("user32.dll")] private static partial int InvalidateRect(nint h, Rect* r, int erase);
    [LibraryImport("user32.dll", StringMarshalling = StringMarshalling.Utf16)] private static partial int SetWindowTextW(nint h, string t);
    [LibraryImport("user32.dll")] private static partial int GetWindowTextW(nint h, char* t, int n);
    [LibraryImport("user32.dll")] private static partial nint SendMessageW(nint h, uint m, nint w, nint l);
    [LibraryImport("user32.dll")] private static partial int GetMessageW(Msg* m, nint h, uint a, uint b);
    [LibraryImport("user32.dll")] private static partial int IsDialogMessageW(nint h, Msg* m);
    [LibraryImport("user32.dll")] private static partial int TranslateMessage(Msg* m);
    [LibraryImport("user32.dll")] private static partial nint DispatchMessageW(Msg* m);
    [LibraryImport("user32.dll")] private static partial void PostQuitMessage(int c);
    [LibraryImport("user32.dll")] private static partial nint SetTimer(nint h, nint id, uint ms, nint call);
    [LibraryImport("user32.dll")] private static partial int KillTimer(nint h, nint id);
    [LibraryImport("user32.dll")] private static partial int MessageBoxW(nint h, char* t, char* c, uint k);
    [LibraryImport("user32.dll")] private static partial nint LoadIconW(nint i, nint n);
    [LibraryImport("user32.dll")] private static partial nint LoadCursorW(nint i, nint n);
    [LibraryImport("user32.dll")] private static partial nint BeginPaint(nint h, Paint* p);
    [LibraryImport("user32.dll")] private static partial int EndPaint(nint h, Paint* p);
    [LibraryImport("user32.dll")] private static partial int FillRect(nint dc, Rect* r, nint b);
    [LibraryImport("gdi32.dll")] private static partial nint CreateSolidBrush(uint c);
    [LibraryImport("gdi32.dll")] private static partial int DeleteObject(nint o);
    [LibraryImport("gdi32.dll")] private static partial nint SelectObject(nint dc, nint o);
    [LibraryImport("gdi32.dll")] private static partial nint GetStockObject(int i);
    [LibraryImport("gdi32.dll")] private static partial int SetBkMode(nint dc, int m);
    [LibraryImport("gdi32.dll")] private static partial int TextOutW(nint dc, int x, int y, char* t, int n);
    [LibraryImport("gdi32.dll")] private static partial nint CreateFontW(int h, int w, int e, int o, int weight, uint i, uint u, uint s, uint set, uint op, uint cp, uint q, uint pf, char* n);
    [LibraryImport("kernel32.dll", StringMarshalling = StringMarshalling.Utf16)] private static partial nint GetModuleHandleW(string? n);
    [LibraryImport("ole32.dll")] private static partial int OleInitialize(nint r);
    [LibraryImport("ole32.dll")] private static partial void CoTaskMemFree(nint p);
    [LibraryImport("shell32.dll")] private static partial nint SHBrowseForFolderW(Folder* b);
    [LibraryImport("shell32.dll")] private static partial int SHGetPathFromIDListW(nint id, char* path);
    [LibraryImport("shlwapi.dll")] private static partial nint SHCreateMemStream(byte* b, uint n);
    [LibraryImport("gdiplus.dll")] private static partial int GdiplusStartup(nint* token, GdiIn* i, void* o);
    [LibraryImport("gdiplus.dll")] private static partial int GdipCreateBitmapFromStream(nint s, nint* img);
    [LibraryImport("gdiplus.dll")] private static partial int GdipCreateFromHDC(nint dc, nint* g);
    [LibraryImport("gdiplus.dll")] private static partial int GdipSetInterpolationMode(nint g, int m);
    [LibraryImport("gdiplus.dll")] private static partial int GdipSetPixelOffsetMode(nint g, int m);
    [LibraryImport("gdiplus.dll")] private static partial int GdipDrawImageRectI(nint g, nint img, int x, int y, int w, int h);
    [LibraryImport("gdiplus.dll")] private static partial int GdipDeleteGraphics(nint g);
}
