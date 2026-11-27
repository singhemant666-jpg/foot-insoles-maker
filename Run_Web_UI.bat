@echo off
cd /d "%~dp0"
echo Starting Foot Insole Report Marker Web UI...
start "" http://127.0.0.1:5050
python app.py
pause
