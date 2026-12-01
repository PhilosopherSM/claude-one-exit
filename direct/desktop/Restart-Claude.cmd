@echo off
echo Restarting Claude Desktop can interrupt active Claude Code tasks.
choice /C YN /N /M "Restart Claude Desktop now? [Y/N] "
if not "%errorlevel%"=="1" exit /b 0
call "%~dp0Reopen-Claude.cmd" --restart
exit /b %errorlevel%
