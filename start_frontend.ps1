# FinWise AI — Start Frontend Dev Server
# Run this from the project root: .\start_frontend.ps1

Set-Location "$PSScriptRoot\frontend"
Write-Host "Starting FinWise AI frontend on http://localhost:5173" -ForegroundColor Cyan
npm run dev
