# Overturn Windows PowerShell Setup Script
$ErrorActionPreference = "Stop"
Write-Host "=== Overturn Setup ===" -ForegroundColor Cyan

if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment (.venv)..."
    python -m venv .venv
}

Write-Host "Installing Python dependencies..."
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (edit OVERTURN_SECRET_KEY before production use)."
}

Write-Host "Running Alembic database migrations..."
& ".\.venv\Scripts\alembic.exe" upgrade head

Write-Host "Setup complete! Run .\scripts\start.ps1 to launch Overturn." -ForegroundColor Green
