param([switch]$Restart, [switch]$Check)
$ErrorActionPreference = 'Stop'
$mutex = [Threading.Mutex]::new($false, 'Local\ClaudeOneExit.WindowLaunch')
$owned = $false

function Show-ExistingClaude([int]$Seconds) {
    & "$PSScriptRoot\Show-ClaudeWindow.ps1" -WaitSeconds $Seconds
    if ($LASTEXITCODE -eq 3) { return $false }
    if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect WSLg windows.' }
    return $true
}

function Get-DesktopInstance {
    $container = 'hk-browser-session-browser-1'
    $running = & docker.exe --context desktop-linux ps --filter "name=^/$container$" --filter status=running --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0 -or $running -ne $container) { return }
    try {
        $rows = & docker.exe --context desktop-linux exec $container ps -eo pid=,ppid=,comm= 2>$null
    } catch { return }
    if ($LASTEXITCODE -ne 0) { return }
    foreach ($row in $rows) {
        if ($row -match '^\s*(\d+)\s+[01]\s+claude-desktop\s*$') { $Matches[1] }
    }
}

function Start-CheckedClaude([string[]]$Options) {
    & wsl.exe -d Ubuntu --cd $PSScriptRoot --exec bash ./Open-Docker-App.sh claude --wslg @Options
    if ($LASTEXITCODE -ne 0) { throw 'Launch blocked. Check Docker, the selected Tailscale exit and WSLg.' }
}

try {
    try { $owned = $mutex.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $owned = $true }
    if (!$owned) { exit 0 }
    if (!$Check -and !$Restart -and (Show-ExistingClaude 0)) { exit 0 }
    & "$PSScriptRoot\Ensure-Docker-Desktop.ps1"
    if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop is unavailable.' }
    if ($Check) { Start-CheckedClaude -Options '--check'; exit 0 }
    $previous = @(Get-DesktopInstance)
    if ($Restart) { Start-CheckedClaude -Options '--restart' }
    else { Start-CheckedClaude }
    $recoverable = !$Restart -and $previous.Count -eq 1
    $seconds = if ($recoverable) { 15 } else { 45 }
    if (!(Show-ExistingClaude $seconds)) {
        $current = @(Get-DesktopInstance)
        if (!$recoverable -or $current.Count -ne 1 -or $current[0] -ne $previous[0]) {
            throw 'No Claude window appeared. Check the WSLg display connection.'
        }
        if (!(Show-ExistingClaude 0)) {
            Start-CheckedClaude -Options '--restart'
            if (!(Show-ExistingClaude 45)) { throw 'Claude Desktop did not reopen.' }
        }
    }
    Start-Process powershell.exe -WindowStyle Hidden -ArgumentList "-NoProfile -STA -File `"$PSScriptRoot\Bridge-Claude-Screenshot.ps1`""
} catch {
    if ($Check) { throw }
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Claude One Exit')
    exit 1
} finally {
    if ($owned) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
