@echo off
title FinWise AI - Frontend

cd /d "%~dp0frontend"

echo.
echo ========================================
echo   FinWise AI Frontend Starting...
echo   URL: http://localhost:5173
echo   Press Ctrl+C to stop
echo ========================================
echo.

npm run dev

pause
