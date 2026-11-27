@echo off
cd /d "%~dp0"
echo ========================================================
echo  Deploying Foot Insole Report Marker to Vercel...
echo ========================================================
echo.
echo If this is your first time, you will be prompted to log in to Vercel.
echo Press any prompts with Enter to accept default settings.
echo.
npx vercel
echo.
pause
