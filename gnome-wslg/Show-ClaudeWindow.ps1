param([int]$WaitSeconds = 15)
$ErrorActionPreference = 'Stop'
Add-Type @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class ClaudeWindow {
    public delegate bool Visitor(IntPtr hwnd, IntPtr data);
    [DllImport("user32")] public static extern bool EnumWindows(Visitor visit, IntPtr data);
    [DllImport("user32")] public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32")] public static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int length);
    [DllImport("user32", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hwnd, StringBuilder text, int length);
    [DllImport("user32")] public static extern bool ShowWindowAsync(IntPtr hwnd, int command);
    [DllImport("user32")] public static extern bool SetForegroundWindow(IntPtr hwnd);
}
'@
$timer = [Diagnostics.Stopwatch]::StartNew()
do {
    $script:found = [IntPtr]::Zero
    [void][ClaudeWindow]::EnumWindows({
        param($hwnd, $unused)
        if ([ClaudeWindow]::IsWindowVisible($hwnd)) {
            $title = [Text.StringBuilder]::new(512)
            [void][ClaudeWindow]::GetWindowText($hwnd,$title,512)
            if ($title.ToString() -match '\bClaude\b.*\(Ubuntu\)$') {
                $class = [Text.StringBuilder]::new(64)
                [void][ClaudeWindow]::GetClassName($hwnd,$class,64)
                if ($class.ToString() -eq 'RAIL_WINDOW') {
                    $script:found = $hwnd
                    return $false
                }
            }
        }
        return $true
    }, [IntPtr]::Zero)
    if ($script:found -ne [IntPtr]::Zero) {
        if ([ClaudeWindow]::IsIconic($script:found)) {
            [void][ClaudeWindow]::ShowWindowAsync($script:found,9)
        }
        [void][ClaudeWindow]::SetForegroundWindow($script:found)
        exit 0
    }
    if ($timer.Elapsed.TotalSeconds -ge $WaitSeconds) { exit 3 }
    Start-Sleep -Milliseconds 400
} while ($true)
