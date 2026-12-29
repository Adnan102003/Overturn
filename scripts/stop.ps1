# Overturn Windows PowerShell Stop Script
Get-CimInstance Win32_Process -Filter "CommandLine LIKE '%apps.api.main:app%' OR CommandLine LIKE '%run_worker.py%'" | ForEach-Object {
    Write-Host "Stopping PID $($_.ProcessId): $($_.Name)"
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
}
Write-Host "Overturn background processes stopped." -ForegroundColor Green
