@echo off
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
python --version >nul 2>&1
if errorlevel 1 goto usepy
python tools\TabletOS-VirtualLab.py --headless --vga std --seconds 840 --after-boot 30 %*
goto done
:usepy
py -3 --version >nul 2>&1
if errorlevel 1 goto missing
py -3 tools\TabletOS-VirtualLab.py --headless --vga std --seconds 840 --after-boot 30 %*
goto done
:missing
echo Python 3 is required: https://www.python.org/downloads/
pause
exit /b 1
:done
set RESULT=%ERRORLEVEL%
echo.
echo Virtual Lab exit code: %RESULT%
pause
exit /b %RESULT%
