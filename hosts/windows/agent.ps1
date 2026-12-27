param([long]$WindowHandle, [string]$Action)
$ErrorActionPreference='Stop'
$window=[IntPtr]$WindowHandle
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
if ($Action -eq 'shot') {
    Add-Type -AssemblyName System.Drawing
    Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class Capture {
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr w, IntPtr dc, int flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
'@
    [void][Capture]::SetProcessDPIAware()
}
$root=[Windows.Automation.AutomationElement]::FromHandle($window)
if ($Action -eq 'activate') {
    $name=[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$env:APP_CONTROL)
    $type=[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ControlTypeProperty,[Windows.Automation.ControlType]::Button)
    $cond=[Windows.Automation.AndCondition]::new($name,$type)
    $buttons=$root.FindAll([Windows.Automation.TreeScope]::Descendants,$cond)
    if ($buttons.Count -ne 1) { throw "Expected one accessible button" }
    $buttons[0].GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
} elseif ($Action -eq 'shot') {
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
}
