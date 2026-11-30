# clear-overlays.ps1 - pre-capture window sweep for full-desktop recording.
#
# Why: autorecorder captures the WHOLE desktop (gdigrab). MinimizeAll() does NOT
# minimize always-on-top (WS_EX_TOPMOST) windows - e.g. a chat-assistant desktop
# app pinned over everything - so they contaminate the take. This minimizes
# topmost + known-overlay windows and reports what's still visible so the caller
# can verify a clean desktop BEFORE recording.
#
#   -FullSweep   also run Shell.Application MinimizeAll() first (use at capture time)
#
# Minimize, don't kill - preserves the user's session. ASCII only (PS 5.1 reads
# .ps1 as ANSI without a BOM; non-ASCII chars break the parser).

[CmdletBinding()]
param([switch]$FullSweep)

Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class Overlay {
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern int GetWindowLong(IntPtr h, int i);
}
"@

$SW_MINIMIZE   = 6
$GWL_EXSTYLE   = -20
$WS_EX_TOPMOST = 0x8
$knownOverlays = @('ChatGPT')   # always-on-top desktop apps that MinimizeAll misses

if ($FullSweep) {
  (New-Object -ComObject Shell.Application).MinimizeAll()
  Start-Sleep -Milliseconds 700
}

function Get-TitledWindows {
  Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle }
}

foreach ($p in Get-TitledWindows) {
  $h = $p.MainWindowHandle
  $ex = [Overlay]::GetWindowLong($h, $GWL_EXSTYLE)
  $isTopmost = ($ex -band $WS_EX_TOPMOST) -ne 0
  $isKnown   = $knownOverlays -contains $p.ProcessName
  if (($isTopmost -or $isKnown) -and [Overlay]::IsWindowVisible($h) -and -not [Overlay]::IsIconic($h)) {
    [void][Overlay]::ShowWindow($h, $SW_MINIMIZE)
    "minimized overlay: {0} - '{1}'" -f $p.ProcessName, $p.MainWindowTitle
  }
}
Start-Sleep -Milliseconds 400

"--- still visible (titled) windows ---"
$visible = Get-TitledWindows | Where-Object {
  [Overlay]::IsWindowVisible($_.MainWindowHandle) -and -not [Overlay]::IsIconic($_.MainWindowHandle)
}
if ($visible) {
  $visible | ForEach-Object { "  [{0}] {1} - {2}" -f $_.Id, $_.ProcessName, $_.MainWindowTitle }
} else {
  "  (none)"
}
