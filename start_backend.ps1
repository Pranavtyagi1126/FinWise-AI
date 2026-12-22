# FinWise AI — Start Backend Server
# Right-click and choose "Run with PowerShell", OR open a terminal and run:
#   powershell -ExecutionPolicy Bypass -File .\start_backend.ps1

Set-Location "$PSScriptRoot\backend"

# Copy .env.example to .env if .env doesn't exist
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example" -ForegroundColor Yellow
    Write-Host "Add your GROQ_API_KEY to .env if you have one (optional)." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  FinWise AI Backend Starting..." -ForegroundColor Cyan
Write-Host "  URL:      http://localhost:8000" -ForegroundColor Green
Write-Host "  API Docs: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "  Press Ctrl+C to stop" -ForegroundColor Yellow
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

py -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
