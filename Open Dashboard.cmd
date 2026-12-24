@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if exist ".venv\eyegaze6.ready" goto launch
:setup
call Setup.cmd
if errorlevel 1 exit /b 1
:launch
".venv\Scripts\python.exe" -m eyegaze.dashboard %*
if errorlevel 1 pause
