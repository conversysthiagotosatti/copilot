# Encerra FastAPI e qualquer Python que use o cloud-copilot-service (libera lock Qdrant local).
$ErrorActionPreference = "SilentlyContinue"
Import-Module NetTCPIP -ErrorAction SilentlyContinue
$serviceDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

Write-Host "Encerrando uvicorn (app.main)..."
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match "uvicorn" -and $_.CommandLine -match "app\.main:app" } |
    ForEach-Object {
        Write-Host "  PID $($_.ProcessId)"
        Stop-Process -Id $_.ProcessId -Force
    }

Write-Host "Encerrando Python em $serviceDir ..."
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -like "*$serviceDir*" } |
    ForEach-Object {
        Write-Host "  PID $($_.ProcessId)"
        Stop-Process -Id $_.ProcessId -Force
    }

foreach ($port in @(8020, 8021, 8022, 8023, 8024)) {
    $allConns = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    $procIds = $allConns | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($procId in $procIds) {
        if ($procId -le 0) { continue }
        try {
            $proc = Get-Process -Id $procId -ErrorAction Stop
            Write-Host "Encerrando porta $port PID $procId ($($proc.ProcessName))..."
            Stop-Process -Id $procId -Force
        } catch {
            Write-Warning "Porta $port PID $procId (fantasma) - taskkill..."
            cmd /c "taskkill /F /PID $procId" 2>$null | Out-Null
        }
    }
}

Start-Sleep -Seconds 2
$lockFile = Join-Path $serviceDir "data\qdrant_local\.lock"
if (Test-Path $lockFile) {
    try {
        Remove-Item $lockFile -Force
        Write-Host "Lock Qdrant removido."
    } catch {
        Write-Warning "Lock ainda em uso. Feche janelas Python/uvicorn manualmente."
    }
}

Write-Host "Pronto. Suba de novo: .\scripts\restart_dev.ps1 -Port 8020"
