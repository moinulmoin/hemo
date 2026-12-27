param([int]$AppPid)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class Capture {
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr w, IntPtr dc, int flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
'@
[void][Capture]::SetProcessDPIAware()
$window=(Get-Process -Id $AppPid).MainWindowHandle
$root=[Windows.Automation.AutomationElement]::FromHandle($window)
$r=$root.Current.BoundingRectangle
$bmp=[Drawing.Bitmap]::new([int]$r.Width,[int]$r.Height)
$g=[Drawing.Graphics]::FromImage($bmp)
$dc=$g.GetHdc()
try { if (![Capture]::PrintWindow($window,$dc,2)) { throw 'PrintWindow' } }
finally { $g.ReleaseHdc($dc); $g.Dispose() }
$stream=[IO.MemoryStream]::new()
$bmp.Save($stream,[Drawing.Imaging.ImageFormat]::Png)
[Convert]::ToBase64String($stream.ToArray())
$stream.Dispose()
$bmp.Dispose()
