$ErrorActionPreference = 'Stop'

$wslg = Join-Path $env:ProgramFiles 'WSL\wslg.exe'
if (-not (Test-Path -LiteralPath $wslg -PathType Leaf)) {
    throw 'WSLg is missing. Install or update WSL first.'
}

$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
$linuxApp = (& $wsl -d Ubuntu --cd $PSScriptRoot --exec /usr/bin/realpath -e ./one-exit-app.py).Trim()
if ($LASTEXITCODE -ne 0 -or -not $linuxApp) {
    throw 'Cannot resolve one-exit-app.py in Ubuntu.'
}

$programs = [Environment]::GetFolderPath('Programs')
if (-not (Test-Path -LiteralPath $programs -PathType Container)) {
    throw 'Cannot locate the current user Start menu.'
}

$folder = Join-Path $programs 'Docker Apps'
New-Item -ItemType Directory -Path $folder -Force | Out-Null

# Remove legacy/extra shortcuts so Start Menu keeps only One Exit, Claude, Firefox, Terminal.
$legacyShortcuts = @(
    'Claude (Docker, Direct).lnk',
    'Claude (Docker, Upstream Proxy).lnk',
    'Firefox (Docker, Direct).lnk',
    'Firefox (Docker, Upstream Proxy).lnk',
    'One Exit - Allow Direct (4h).lnk',
    'One Exit - Proxy Only.lnk',
    'Safe Shutdown.lnk',
    'Ubuntu + Docker.lnk'
)
foreach ($old in $legacyShortcuts) {
    $oldPath = Join-Path $folder $old
    if (Test-Path -LiteralPath $oldPath) {
        Remove-Item -LiteralPath $oldPath -Force
    }
}

$links = New-Object -ComObject WScript.Shell
$iconDir = Join-Path $env:LOCALAPPDATA 'Temp\WSLDVCPlugin\Ubuntu'
$customIconDir = Join-Path $env:LOCALAPPDATA 'ClaudeOneExit\icons'
New-Item -ItemType Directory -Path $customIconDir -Force | Out-Null

# Render crisp Windows .ico files from project SVGs when available
$icoGen = @"
import pathlib, struct, sys
import gi
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf
def svg_to_ico(svg_path, ico_path):
    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(svg_path, 256, 256, True)
    ok, png_bytes = pb.save_to_bufferv('png', [], [])
    if not ok: return
    # Standard PNG-in-ICO container (supported natively by Windows Vista/10/11)
    header = struct.pack('<HHH', 0, 1, 1)
    entry = struct.pack('<BBBBHHII', 0, 0, 0, 0, 1, 32, len(png_bytes), 22)
    pathlib.Path(ico_path).write_bytes(header + entry + bytes(png_bytes))
svg_to_ico(sys.argv[1], sys.argv[2])
"@
$oneExitSvg = Join-Path (Split-Path $PSScriptRoot -Parent) 'assets\one-exit.svg'
$dashSvg = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) 'wslg-dashboard\assets\wslg-dashboard.svg'
$oneExitIco = Join-Path $customIconDir 'one-exit.ico'
$dashIco = Join-Path $customIconDir 'wslg-dashboard.ico'
if (Test-Path -LiteralPath $oneExitSvg) {
    $wslSvg = (& $wsl -d Ubuntu -- wslpath -u ($oneExitSvg -replace '\\', '/')).Trim()
    $wslIco = (& $wsl -d Ubuntu -- wslpath -u ($oneExitIco -replace '\\', '/')).Trim()
    & $wsl -d Ubuntu -- /usr/bin/python3 -c $icoGen $wslSvg $wslIco
}
if (Test-Path -LiteralPath $dashSvg) {
    $wslSvg = (& $wsl -d Ubuntu -- wslpath -u ($dashSvg -replace '\\', '/')).Trim()
    $wslIco = (& $wsl -d Ubuntu -- wslpath -u ($dashIco -replace '\\', '/')).Trim()
    & $wsl -d Ubuntu -- /usr/bin/python3 -c $icoGen $wslSvg $wslIco
}

$wt = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\wt.exe'
$termTarget = if (Test-Path -LiteralPath $wt) { $wt } else { $wsl }
$termArgs = if (Test-Path -LiteralPath $wt) {
    "new-tab --title `"One Exit`" -- wsl.exe -d Ubuntu -- /usr/bin/python3 `"$linuxApp`" --attach-terminal"
} else {
    "-d Ubuntu -- /usr/bin/python3 `"$linuxApp`" --attach-terminal"
}
$termIcon = if (Test-Path -LiteralPath $wt) { $wt } else { Join-Path $env:SystemRoot 'System32\cmd.exe' }

$dashIconFinal = if (Test-Path -LiteralPath $dashIco) { $dashIco } else { Join-Path $env:SystemRoot 'System32\shell32.dll' }
$oneExitIconFinal = if (Test-Path -LiteralPath $oneExitIco) { $oneExitIco } else { Join-Path $env:SystemRoot 'System32\shell32.dll' }

$wslDashBin = (& $wsl -d Ubuntu -- bash -lc 'echo "$HOME/.local/bin/wslg-dashboard"').Trim()
$entries = @(
    @{ File = 'WSLg Dashboard.lnk';    Target = $wslg;       Args = "-d Ubuntu -- `"$wslDashBin`"";                                 Desc = 'WSLg Dashboard (Home & App Library for Docker / Host)'; Icon = $dashIconFinal; IconIdx = 0 },
    @{ File = 'One Exit.lnk';          Target = $wslg;       Args = "-d Ubuntu -- /usr/bin/python3 `"$linuxApp`"";                  Desc = 'One Exit (Network Status & Mode Control)'; Icon = $oneExitIconFinal; IconIdx = 0 },
    @{ File = 'Claude (Docker).lnk';   Target = $wslg;       Args = "-d Ubuntu -- /usr/bin/python3 `"$linuxApp`" --launch claude";  Desc = 'Open Claude in active Docker mode.';   Icon = (Join-Path $iconDir 'com.anthropic.Claude.ico'); IconIdx = 0 },
    @{ File = 'Firefox (Docker).lnk';  Target = $wslg;       Args = "-d Ubuntu -- /usr/bin/python3 `"$linuxApp`" --launch firefox"; Desc = 'Open Firefox in active Docker mode.';  Icon = (Join-Path $iconDir 'firefox-esr.ico'); IconIdx = 0 },
    @{ File = 'Terminal (Docker).lnk'; Target = $termTarget; Args = $termArgs;                                                     Desc = 'Open Windows Terminal attached to active Docker container.'; Icon = $termIcon; IconIdx = 0 }
)

foreach ($entry in $entries) {
    $file = Join-Path $folder $entry.File
    $link = $links.CreateShortcut($file)
    $link.TargetPath = $entry.Target
    $link.Arguments = $entry.Args
    $link.WorkingDirectory = $PSScriptRoot
    $link.Description = $entry.Desc
    if (Test-Path -LiteralPath $entry.Icon) {
        $link.IconLocation = "$($entry.Icon),$($entry.IconIdx)"
    }
    $link.Save()
    Write-Output $file
}
