# Testing aid: starts the built app on test data, presses keys, takes window pictures and prints memory use.
param([string]$Keys="", [string]$Out="shot", [int]$W=0, [int]$H=0, [int]$Wait=5, [switch]$Keep, [switch]$Minimize, [string]$App="out\app")
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class U {
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 public delegate bool E(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, E e, IntPtr l);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, System.Text.StringBuilder b, int n);
 public static IntPtr Input(IntPtr top) { IntPtr f=top; EnumChildWindows(top,(h,l)=>{ var b=new System.Text.StringBuilder(200); GetClassName(h,b,200); if(b.ToString().Contains("InputSite")) { f=h; return false; } return true; },IntPtr.Zero); return f; }
 [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x,int y,int w,int t,uint f);
 public struct R { public int L,T,Rt,B; } }
"@
[void][U]::SetProcessDPIAware()
$exe = if ([IO.Path]::IsPathRooted($App)) { Join-Path $App "Otium.exe" } else { Join-Path $PSScriptRoot "$App\Otium.exe" }
$p = Get-Process Otium -ErrorAction SilentlyContinue | Where-Object Path -eq $exe | Select-Object -First 1
if (-not $p) { $p = Start-Process $exe -PassThru; Start-Sleep $Wait }
$p.Refresh(); if ($p.HasExited) { "exited with code $($p.ExitCode)"; if (Test-Path "$env:EH_HOME\app.log") { Get-Content "$env:EH_HOME\app.log" -Tail 25 }; return }
$h = $p.MainWindowHandle
if ($h -eq 0) { "no window"; if (Test-Path "$env:EH_HOME\app.log") { Get-Content "$env:EH_HOME\app.log" -Tail 25 }; if (-not $p.HasExited) { $p.Kill() }; return }
if ($W) { [void][U]::SetWindowPos($h,0,20,20,$W,$H,4); Start-Sleep 1 }
function Snap($name) { $r = New-Object U+R; [void][U]::GetWindowRect($h,[ref]$r); $b = New-Object Drawing.Bitmap ($r.Rt-$r.L),($r.B-$r.T); $g=[Drawing.Graphics]::FromImage($b); $dc=$g.GetHdc(); [void][U]::PrintWindow($h,$dc,2); $g.ReleaseHdc($dc); $f=Join-Path $env:EH_SHOTS "$name.png"; $b.Save($f); $g.Dispose(); $b.Dispose(); $f }
function Mem($n) { $p.Refresh(); $c0=$p.TotalProcessorTime.TotalMilliseconds; Start-Sleep 3; $p.Refresh(); "$n private $([math]::Round($p.PrivateMemorySize64/1MB)) MB, working $([math]::Round($p.WorkingSet64/1MB)) MB, cpu $([math]::Round(($p.TotalProcessorTime.TotalMilliseconds-$c0)/30,2))% of one core; engine $([math]::Round(((Get-CimInstance Win32_Process -Filter "Name like 'python%' and CommandLine like '%--parent $($p.Id)%'" | Measure-Object WorkingSetSize -Sum).Sum)/1MB)) MB" }
Snap $Out; Mem "open:"
# Never uses global keystrokes: everything below is addressed to this window only, so it cannot type into another program.
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$vk = @{ LEFT=0x25; UP=0x26; RIGHT=0x27; DOWN=0x28; ENTER=0x0D }
function Find($name) { $root=[Windows.Automation.AutomationElement]::FromHandle($h); $all=$root.FindAll('Descendants',(New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::NameProperty,$name))); foreach ($e in $all) { if ($e.Current.ControlType.ProgrammaticName -match 'Button|Edit|MenuItem') { return $e } }; if ($all.Count) { $all[0] } }
if ($Keys) { $n=0; foreach ($k in $Keys.Split('|')) { $n++
  if ($k -match '^sleep (\d+)$') { Start-Sleep ([int]$Matches[1]) }
  elseif ($k -match '^scroll (\d+)$') { $root=[Windows.Automation.AutomationElement]::FromHandle($h); $done=$false; foreach ($e in $root.FindAll('Descendants',(New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::IsScrollPatternAvailableProperty,$true)))) { $sp=$e.GetCurrentPattern([Windows.Automation.ScrollPattern]::Pattern); if ($sp.Current.VerticallyScrollable) { $sp.SetScrollPercent(-1,[double]$Matches[1]); $done=$true; break } }; if (-not $done) { 'nothing to scroll' } }
  elseif ($vk[$k]) { $t=[U]::Input($h); [void][U]::PostMessage($t,0x100,$vk[$k],1); [void][U]::PostMessage($t,0x101,$vk[$k],[IntPtr]0xC0000001L) }
  elseif ($k -match '^(.+?)=(.*)$') { $e=Find $Matches[1]; $t=$Matches[2]; $q=$null; if ($e -and $e.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern,[ref]$q)) { $q.SetValue($t); Start-Sleep 4 } else { "cannot type in: $k" } }
  else { $e=Find $k; if (-not $e) { "not found: $k"; continue }; $q=$null
    if ($e.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern,[ref]$q)) { $q.Select() } elseif ($e.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern,[ref]$q)) { $q.Invoke() } else { "no action: $k" } }
  Start-Sleep -Milliseconds 2200; [void](Snap "$Out-$n"); "$n $k" }; Mem "after:" }
if ($Minimize) { [void][U]::ShowWindow($h,6); Start-Sleep 7; Mem "minimized:"; [void][U]::ShowWindow($h,9); Start-Sleep 3; Snap "$Out-back"; Mem "restored:" }
if (-not $Keep) { [void]$p.CloseMainWindow(); Start-Sleep 1; "closed: $($p.HasExited)" }
