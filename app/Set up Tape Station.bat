@echo off
cd /d "%~dp0"
echo Setting up Tape Station...
python -m pip install --quiet numpy pillow pyserial imageio-ffmpeg || goto bad
python station.py --install || goto bad
python station.py --start || goto bad
echo All set. You can close this window.
timeout /t 8 >nul
exit /b 0
:bad
echo.
echo Something went wrong. Take a screenshot of this window for Claude.
pause
