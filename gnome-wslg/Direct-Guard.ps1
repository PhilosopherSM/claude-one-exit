param([ValidateSet('Check','Lock','Allow')][string]$Action='Check',[switch]$Quiet)
$ErrorActionPreference='Stop'
$folder=Join-Path $env:LOCALAPPDATA 'ClaudeOneExit'
$file=Join-Path $folder 'direct-until.txt'
function Get-NetworkIdentity {
    $profiles=@(Get-NetConnectionProfile | Where-Object IPv4Connectivity -eq 'Internet')
    if ($profiles.Count -ne 1) {return 'UNKNOWN'}
    $i=$profiles[0].InterfaceIndex
    $gw=@(Get-NetRoute -InterfaceIndex $i -DestinationPrefix '0.0.0.0/0')
    if ($gw.Count -ne 1) {return 'UNKNOWN'}
    $mac=(Get-NetNeighbor -InterfaceIndex $i -IPAddress $gw[0].NextHop -ErrorAction SilentlyContinue).LinkLayerAddress
    if (!$mac -or $mac -eq '00-00-00-00-00-00') {return 'UNKNOWN'}
    $id="$($profiles[0].Name)|$i|$($gw[0].NextHop)|$mac"
    return [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($id))
}
$proxyProject = if ($env:ONE_EXIT_PROXY_PROJECT) { $env:ONE_EXIT_PROXY_PROJECT } else { 'one-exit-proxy' }
$proxyDesktop = "$proxyProject-desktop-1"
if ($Action -ne 'Check') {
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $until=0L
    $network='LOCKED'
    $message='Proxy only. New Direct launches blocked. Existing connections unchanged.'
    if ($Action -eq 'Allow') {
        $network=Get-NetworkIdentity
        if ($network -eq 'UNKNOWN') {throw 'Cannot identify the network. Direct stays locked.'}
        if ((New-Object -ComObject WScript.Shell).Popup('Allow Direct mode on this network for 4 hours? Direct connects to Tailscale without an upstream proxy. Choose No if you require Upstream Proxy here.',0,'One Exit',292) -ne 6) {exit 1}
        $until=[DateTime]::UtcNow.AddHours(4).Ticks
        $message='Direct allowed for 4 hours. Lock before changing networks. Running gateways are not stopped.'
    }
    [IO.File]::WriteAllText($file,"$until|$network")
    (New-Object -ComObject WScript.Shell).Popup($message,6,'One Exit',64) | Out-Null
    exit 0
}
$until=0L
$grant=if(Test-Path -LiteralPath $file){[IO.File]::ReadAllText($file).Split('|')}else{@('0','LOCKED')}
if ($grant.Count -eq 2 -and [long]::TryParse($grant[0],[ref]$until) -and $until -gt [DateTime]::UtcNow.Ticks -and $grant[1] -ne 'UNKNOWN' -and $grant[1] -eq (Get-NetworkIdentity)) {
    if (Test-Path '\\.\pipe\dockerDesktopLinuxEngine') {
        $busy = & docker.exe --context desktop-linux ps --filter "name=^/$proxyDesktop$" --format '{{.Names}}'
        if ($LASTEXITCODE -ne 0) {exit 1}
        if ($busy) {
            $message="Shared profile in use. Quit proxy apps and stop $proxyDesktop first."
            if ($Quiet) {Write-Output $message} else {(New-Object -ComObject WScript.Shell).Popup($message,12,'One Exit',48) | Out-Null}
            exit 1
        }
    }
    exit 0
}
$message='Direct is locked. Use Upstream Proxy or choose One Exit - Allow Direct in Start.'
if ($Quiet) {Write-Output $message} else {(New-Object -ComObject WScript.Shell).Popup($message,12,'One Exit',48) | Out-Null}
exit 1
