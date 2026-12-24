@echo off
echo Restarting Claude Desktop can interrupt active Claude Code tasks.
powershell.exe -NoProfile -File "%~dp0..\..\gnome-wslg\Confirm-ClaudeRestart.ps1"
if errorlevel 1 exit /b 0
call "%~dp0Reopen-Claude.cmd" --restart
exit /b %errorlevel%
