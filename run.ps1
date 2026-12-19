$ErrorActionPreference = "Stop"
if (-not (Test-Path ".venv")) {
    Write-Host "Run ./setup.ps1 first." -ForegroundColor Yellow
    exit 1
}
Write-Host "Starting AgentForge Flagship at http://127.0.0.1:8000" -ForegroundColor Cyan
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
