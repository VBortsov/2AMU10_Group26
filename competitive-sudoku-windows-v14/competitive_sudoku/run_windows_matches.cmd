@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python -m benchmarks.matches %*
) else (
    py -3 -m benchmarks.matches %*
)
if errorlevel 1 (
    echo Match run stopped. Check the message above.
    pause
    exit /b 1
)
pause
