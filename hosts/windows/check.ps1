param([switch]$Install)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:APP_FILES_DIR=$PSScriptRoot
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Drawing
Add-Type @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class Native {
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindowEx(IntPtr w,IntPtr a,string cls,string title);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr w,int m,int a,int b);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessage(IntPtr w,int m,int a,StringBuilder s);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr w, IntPtr dc, int flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr w);
    [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr w,int x,int y,int width,int height,bool repaint);
    [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr w,ref System.Drawing.Point p);
    public static IntPtr Child(IntPtr w) { return FindWindowEx(w,IntPtr.Zero,"Edit",null); }
    public static string Read(IntPtr w) {
        var buf=new StringBuilder(4096);
        SendMessage(w,13,4096,buf);
        return buf.ToString();
    }
}
'@ -ReferencedAssemblies System.Drawing
[void][Native]::SetProcessDPIAware()
function Shot($name,$window=$hw) {
    $rect=[Windows.Automation.AutomationElement]::FromHandle($window).Current.BoundingRectangle
    $bmp=[Drawing.Bitmap]::new([int]$rect.Width,[int]$rect.Height)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $dc=$g.GetHdc()
    try { if (![Native]::PrintWindow($window,$dc,2)) { throw 'PrintWindow' } }
    finally { $g.ReleaseHdc($dc); $g.Dispose() }
    $bmp.Save("$PSScriptRoot\$name.png",[Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
}
function TypeText($s) {
    foreach ($ch in $s.ToCharArray()) { [void][Native]::SendMessage($ed,258,[int]$ch,1) }
}
function Await($test) {
    foreach ($i in 1..80) {
        if ($proc.HasExited) { throw "Notes exited: $($proc.ExitCode)" }
        if (& $test) { return }
        Start-Sleep -Milliseconds 100
    }
    throw "timeout: $test"
}
function Named($name) {
    $cond=[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$name)
    $root.FindFirst([Windows.Automation.TreeScope]::Descendants,$cond)
}
function ReadNote {
    [IO.File]::ReadAllText("$PSScriptRoot\file-note-1").Replace("`n","`r`n")
}
if ((Test-Path note.txt) -or (Test-Path 'file-note-*')) { throw 'Run in a fresh directory' }
$exe="$PSScriptRoot\Notes.exe"
$folder="$env:LOCALAPPDATA\Programs\app.notes"
$key="HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\app.notes"
$menu=Join-Path ([Environment]::GetFolderPath('Programs')) 'app.notes'
if ($Install -and ((Test-Path $folder) -or (Test-Path $key) -or (Test-Path $menu))) {
    throw 'Existing installation: refusing to overwrite'
}
try {
if ($Install) {
    $setup=Start-Process "$PSScriptRoot\Notes-Setup.exe" -ArgumentList '/S' -Wait -PassThru
    $exe="$folder\Notes.exe"
    if ($setup.ExitCode -or !(Test-Path $exe) -or !(Test-Path $key) -or !(Test-Path "$menu\Notes.lnk")) {
        throw 'Installation failed'
    }
    'Per-user installation verified'
}
foreach ($pass in 1,2) {
    $proc=Start-Process $exe -WorkingDirectory $PSScriptRoot -PassThru
    try {
        Await { $proc.Refresh(); $proc.MainWindowHandle -ne 0 }
        $hw=$proc.MainWindowHandle
        $root=[Windows.Automation.AutomationElement]::FromHandle($hw)
        "Notes PID $($proc.Id), HWND $hw, $($root.Current.BoundingRectangle)"
        Await { [Native]::Child($hw) -ne [IntPtr]::Zero }
        $ed=[Native]::Child($hw)
        $child=[Windows.Automation.AutomationElement]::FromHandle($ed)
        "Edit visible: $(!$child.Current.IsOffscreen), bounds $($child.Current.BoundingRectangle)"
        "DPI: $([Native]::GetDpiForWindow($hw))"
        if ($child.Current.IsOffscreen) { throw 'editor hidden' }
        [void][Native]::SendMessage($ed,513,1,0x00080008)
        [void][Native]::SendMessage($ed,514,0,0x00080008)
        $expected="Winter notes`r`nBuy hot tea"
        if ($pass -eq 1) {
            TypeText "Winter notes`rBuy tea"
            if ([Native]::Read($ed) -cne "Winter notes`r`nBuy tea") { throw 'typing mismatch' }
            "Typed: $([Native]::Read($ed))"
            foreach ($i in 1..3) { [void][Native]::SendMessage($ed,256,37,1) }
            TypeText 'hot '
            "Edited: $([Native]::Read($ed))"
            Await { [Native]::Read($ed) -eq $expected }
            Await { $null -ne (Named 'Edited') }
            Shot 'native' $ed
            Shot 'edited'
            $button=(Named 'Save').Current.BoundingRectangle
            $p=[Drawing.Point]::new([int]($button.X+$button.Width/2),[int]($button.Y+$button.Height/2))
            [void][Native]::ScreenToClient($hw,[ref]$p)
            $pt=($p.Y -shl 16) + $p.X
            [void][Native]::SendMessage($hw,513,1,$pt)
            [void][Native]::SendMessage($hw,514,0,$pt)
            Await { Test-Path file-note-1 }
            if ((ReadNote) -cne $expected) { throw 'disk mismatch' }
            Await { $null -ne (Named 'Saved') }
            if (!(Test-Path file-note-index) -or (Test-Path note.txt)) { throw 'unexpected storage layout' }
            Shot 'saved'
            $proc.Kill()
            $proc.WaitForExit()
            'Killed'
        } else {
            "Restored: $([Native]::Read($ed))"
            if ([Native]::Read($ed) -cne $expected) { throw 'restore mismatch' }
            Shot 'restored'
            TypeText 'A'
            $updated=[Native]::Read($ed)
            if ($updated -ceq $expected) { throw 'second edit failed' }
            Await { $null -ne (Named 'Edited') }
            $btn=Named 'Save'
            "UIA: $($btn.Current.ControlType.ProgrammaticName) $($btn.Current.Name)"
            $btn.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            Await { (ReadNote) -ceq $updated }
            Await { $null -ne (Named 'Saved') }
            "Invoke saved: $updated"
            Shot 'invoked'
            $theme=Named 'Dark'
            if (!$theme) { $theme=Named 'Light' }
            $oldName=$theme.Current.Name
            $theme.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            Await { $null -eq (Named $oldName) }
            Start-Sleep -Milliseconds 350
            Shot 'theme'
            [void][Native]::SendMessage($ed,177,0,7)
            TypeText 'Select'
            $updated='Select'+$updated.Substring(7)
            if ([Native]::Read($ed) -cne $updated) { throw 'replacement failed' }
            $old=$child.Current.BoundingRectangle.Width
            $r=$root.Current.BoundingRectangle
            [void][Native]::MoveWindow($hw,$r.X,$r.Y,540,400,$true)
            Await {
                $bounds=$child.Current.BoundingRectangle
                $bounds.Width -ne $old -and $bounds.Width -gt 380 -and $bounds.Width -lt 540 -and
                    $bounds.Left -lt $r.Left+100
            }
            Start-Sleep -Milliseconds 350
            if ([Native]::Read($ed) -cne $updated) { throw 'resize lost edit' }
            Shot 'compact'
        }
    } finally {
        if (!$proc.HasExited) { [void]$proc.CloseMainWindow(); if (!$proc.WaitForExit(1500)) { $proc.Kill() } }
        $proc.Dispose()
    }
}
} finally {
    if ($Install -and (Test-Path "$folder\Uninstall.exe")) {
        $uninstall=Start-Process "$folder\Uninstall.exe" -ArgumentList '/S' -Wait -PassThru
        if ($uninstall.ExitCode -or (Test-Path $folder) -or (Test-Path $key) -or (Test-Path $menu)) {
            throw 'Incomplete uninstall'
        }
        'Uninstalled: no program folder, Start menu folder or registry entry'
    }
}
