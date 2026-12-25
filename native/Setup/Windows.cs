using System.Runtime.InteropServices;
using System.Runtime.InteropServices.Marshalling;

namespace Otium.Setup;

/// Windows' own dialogs: a question and a message.
static unsafe partial class Box
{
    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    struct Config
    {
        public uint Size; public nint Parent, Instance; public uint Flags, Common; public nint Title, Icon, Main, Content; public uint ButtonCount; public nint Buttons; public int Default; public uint RadioCount; public nint Radios; public int DefaultRadio;
        public nint Verify, Expanded, ExpandedLabel, CollapsedLabel, FooterIcon, Footer; public delegate* unmanaged<nint, uint, nint, nint, nint, int> Callback; public nint Data; public uint Width;
    }
    [StructLayout(LayoutKind.Sequential, Pack = 1)] struct Choice { public int Id; public nint Text; }
    [LibraryImport("comctl32.dll")] private static partial int TaskDialogIndirect(Config* c, int* button, int* radio, int* ticked);
    [LibraryImport("user32.dll")] private static partial nint SendMessageW(nint h, uint m, nint w, nint l);
    [LibraryImport("kernel32.dll", StringMarshalling = StringMarshalling.Utf16)] private static partial nint GetModuleHandleW(string? name);

    static int Show(string title, string main, string text, string? go, string? tick, ref bool ticked, uint flags, nint icon)
    {
        fixed (char* t = title, m = main, x = text, g = go, v = tick)
        {
            var b = new Choice { Id = 100, Text = (nint)g }; int hit = 0, on = 0;
            var c = new Config { Size = (uint)sizeof(Config), Flags = flags | (ticked && tick is not null ? 0x100u : 0) | 0x1000000u, Common = go is null ? 1u : 8u, Title = (nint)t, Icon = icon, Main = (nint)m, Content = (nint)x, ButtonCount = go is null ? 0u : 1u, Buttons = (nint)(&b), Default = go is null ? 0 : 100, Verify = (nint)v, Instance = GetModuleHandleW(null) };
            var r = TaskDialogIndirect(&c, &hit, null, &on); if (r != 0) Marshal.ThrowExceptionForHR(r);
            ticked = on != 0; return hit;
        }
    }
    const nint Ours = 32512;                            // the program's own icon
    public static bool Ask(string title, string main, string text, string go, string? tick, ref bool ticked) => Show(title, main, text, go, tick, ref ticked, 0x8, Ours) == 100;
    public static void Tell(string title, string main, string text, bool bad) { var no = false; Show(title, main, text, null, null, ref no, 0x8, bad ? 65535 : Ours); }
}

[GeneratedComInterface, Guid("000214F9-0000-0000-C000-000000000046")]
partial interface IShellLinkW
{
    void GetPath(nint a, int b, nint c, uint d); void GetIDList(out nint a); void SetIDList(nint a); void GetDescription(nint a, int b);
    void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s); void GetWorkingDirectory(nint a, int b); void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
    void GetArguments(nint a, int b); void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s); void GetHotkey(out short a); void SetHotkey(short a); void GetShowCmd(out int a); void SetShowCmd(int a);
    void GetIconLocation(nint a, int b, out int c); void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i); void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r); void Resolve(nint h, uint f); void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
}
[GeneratedComInterface, Guid("0000010b-0000-0000-C000-000000000046")]
partial interface IPersistFile
{
    void GetClassID(out Guid id); [PreserveSig] int IsDirty(); void Load([MarshalAs(UnmanagedType.LPWStr)] string file, uint mode); void Save([MarshalAs(UnmanagedType.LPWStr)] string file, [MarshalAs(UnmanagedType.Bool)] bool remember);
}
static unsafe partial class Shortcut
{
    [LibraryImport("ole32.dll")] private static partial int CoCreateInstance(in Guid cls, nint outer, uint where, in Guid iid, out nint made);
    public static void Write(string file, string target, string folder)
    {
        Marshal.ThrowExceptionForHR(CoCreateInstance(new Guid("00021401-0000-0000-C000-000000000046"), 0, 1, typeof(IShellLinkW).GUID, out var p));
        try
        {
            var o = new StrategyBasedComWrappers().GetOrCreateObjectForComInstance(p, CreateObjectFlags.UniqueInstance); var link = (IShellLinkW)o;
            link.SetPath(target); link.SetWorkingDirectory(folder); link.SetDescription("Everything you watch, play, read and hear"); link.SetIconLocation(target, 0); ((IPersistFile)o).Save(file, true);
        }
        finally { Marshal.Release(p); }
    }
}
