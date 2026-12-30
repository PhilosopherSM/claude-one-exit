#!/bin/bash
guard="$(dirname "$(realpath "$0")")/Direct-Guard.ps1"
/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -File "$(wslpath -w "$guard")" || exit 1
set -eu
script=$(dirname "$(realpath "$0")")/Launch-Claude.ps1
exec /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -WindowStyle Hidden -File "$(wslpath -w "$script")"
