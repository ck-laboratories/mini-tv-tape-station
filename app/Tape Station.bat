@echo off
cd /d "%~dp0"
python station.py --start || pause
