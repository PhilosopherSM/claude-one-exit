@echo off
powershell.exe -NoProfile -File "%~dp0..\..\gnome-wslg\Direct-Guard.ps1" || exit /b 1
setlocal
powershell.exe -NoProfile -File "%~dp0..\..\gnome-wslg\Ensure-Docker-Desktop.ps1" || goto failed
wsl.exe -d Ubuntu --cd "%~dp0..\..\gnome-wslg" -- bash ./Open-Docker-App.sh claude --wslg %* || goto failed
if /i "%~1"=="--check" exit /b 0
powershell.exe -NoProfile -File "%~dp0..\..\gnome-wslg\Show-ClaudeWindow.ps1"
if not errorlevel 1 goto ready
if not "%errorlevel%"=="3" goto failed
if /i "%~1"=="--restart" goto failed
echo Claude has no visible WSLg window. Restarting it may interrupt active Claude Code tasks.
powershell.exe -NoProfile -File "%~dp0..\..\gnome-wslg\Confirm-ClaudeRestart.ps1"
if errorlevel 1 exit /b 1
wsl.exe -d Ubuntu --cd "%~dp0..\..\gnome-wslg" -- bash ./Open-Docker-App.sh claude --wslg --restart || goto failed
powershell.exe -NoProfile -File "%~dp0..\..\gnome-wslg\Show-ClaudeWindow.ps1" -WaitSeconds 30 || goto failed
:ready
start "" /min powershell.exe -WindowStyle Hidden -NoProfile -STA -File "%~dp0..\..\gnome-wslg\Bridge-Claude-Screenshot.ps1"
exit /b 0

:failed
echo Could not reopen Claude. Review the last step shown above.
if /i not "%~1"=="--check" pause
exit /b 1
