@echo off
title FinWise AI - Backend Server

cd /d "%~dp0backend"

echo.
echo ========================================
echo   FinWise AI Backend Starting...
echo   URL:      http://localhost:8000
echo   API Docs: http://localhost:8000/docs
echo   Press Ctrl+C to stop
echo ========================================
echo.

REM Create .env if it doesn't exist
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Created .env from .env.example
)

py -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

pause
