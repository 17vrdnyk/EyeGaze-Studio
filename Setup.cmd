@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -c "import sys; sys.exit(sys.version_info[:2] != (3,12))" 2>nul
    if errorlevel 1 (
        py -3.12 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m unittest discover -s tests
if errorlevel 1 goto failed
echo ready> ".venv\eyegaze6.ready"
echo Setup complete. Open Dashboard.cmd starts EyeGaze Studio.
pause
exit /b 0
:failed
echo Check Python 3.12, internet access and the error above.
pause
exit /b 1
