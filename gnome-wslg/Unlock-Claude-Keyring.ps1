param([Parameter(Mandatory=$true)][string]$Container)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$dir = Join-Path $env:LOCALAPPDATA 'ClaudeOneExit'
[IO.Directory]::CreateDirectory($dir) | Out-Null
$file = Join-Path $dir 'desktop-keyring.dpapi'
$scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
if (-not [IO.File]::Exists($file)) {
    & docker.exe --context desktop-linux exec $Container test -f /home/node/.local/share/keyrings/login.keyring
    if ($LASTEXITCODE -ne 1) { throw 'Cannot initialize a new key for the existing keyring.' }
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $protected = [Security.Cryptography.ProtectedData]::Protect($bytes,$null,$scope)
    $temp = Join-Path $dir ([Guid]::NewGuid().ToString())
    [IO.File]::WriteAllBytes($temp,$protected)
    try { [IO.File]::Move($temp,$file) }
    catch [IO.IOException] { if (-not [IO.File]::Exists($file)) { throw } }
    finally { if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) } }
}
$bytes = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($file),$null,$scope)
if ($Container -notmatch '^[a-zA-Z0-9_.-]+$') { throw 'Invalid container name.' }
# Fast path: if login keyring is already unlocked, nothing to do.
$existing = & docker.exe --context desktop-linux exec $Container dbus-send --session --print-reply --reply-timeout=3000 --dest=org.freedesktop.secrets /org/freedesktop/secrets/collection/login org.freedesktop.DBus.Properties.Get string:org.freedesktop.Secret.Collection string:Locked 2>$null
if ($LASTEXITCODE -eq 0 -and ($existing -match 'boolean false\s*$')) { exit 0 }
# Kill any stale D-Bus-activated locked daemon so --unlock owns org.freedesktop.secrets cleanly.
& docker.exe --context desktop-linux exec $Container sh -c 'pkill -x gnome-keyring-daemon 2>/dev/null || true'
$start = New-Object Diagnostics.ProcessStartInfo
$start.FileName = (Get-Command docker.exe).Source
$start.Arguments = "--context desktop-linux exec -i -e GNOME_KEYRING_CONTROL=/run/desktop/keyring $Container gnome-keyring-daemon --unlock --replace --components=secrets"
$start.UseShellExecute = $false
$start.RedirectStandardInput = $true
$start.RedirectStandardOutput = $true
$process = [Diagnostics.Process]::Start($start)
$process.StandardInput.Write([Convert]::ToBase64String($bytes))
$process.StandardInput.Close()
$null = $process.StandardOutput.ReadToEnd()
$process.WaitForExit()
if ($process.ExitCode -ne 0) { throw 'Could not unlock Claude Desktop keyring.' }
$state = & docker.exe --context desktop-linux exec $Container dbus-send --session --print-reply --reply-timeout=5000 --dest=org.freedesktop.secrets /org/freedesktop/secrets/collection/login org.freedesktop.DBus.Properties.Get string:org.freedesktop.Secret.Collection string:Locked
if ($LASTEXITCODE -ne 0 -or -not ($state -match 'boolean false\s*$')) { throw 'Claude Desktop keyring is locked.' }
