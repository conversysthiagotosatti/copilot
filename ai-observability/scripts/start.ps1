# Sobe o AI Observability (FastAPI :8030)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Error "venv nao encontrado. Rode: .\scripts\setup_monitoring.ps1"
}
$conn = Get-NetTCPConnection -LocalPort 8030 -State Listen -ErrorAction SilentlyContinue
if ($conn) {
    $procId = $conn.OwningProcess
    Write-Host "Encerrando processo na porta 8030 (PID $procId)..."
    Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}
Write-Host "Subindo ai-observability em http://127.0.0.1:8030 ..."
Start-Process -FilePath $py -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8030") -WorkingDirectory $Root -WindowStyle Normal
