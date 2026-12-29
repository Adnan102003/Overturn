# Overturn Windows PowerShell Start Script
$ErrorActionPreference = "Stop"
Write-Host "Starting Overturn API & Web Console at http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Write-Host "Interactive OpenAPI Docs: http://127.0.0.1:8000/docs" -ForegroundColor Gray
& ".\.venv\Scripts\uvicorn.exe" apps.api.main:app --host 127.0.0.1 --port 8000
