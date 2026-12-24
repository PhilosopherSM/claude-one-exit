#!/bin/bash
set -eu
script=$(dirname "$(realpath "$0")")/Launch-Claude.ps1
exec /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -WindowStyle Hidden -File "$(wslpath -w "$script")"
