# Sobe apenas o Qdrant (Docker) para dev com QDRANT_MODE=server.
$ErrorActionPreference = "Stop"
$serviceDir = Split-Path $PSScriptRoot -Parent
$compose = Join-Path $serviceDir "infra\docker\docker-compose.yml"

if (-not (Test-Path $compose)) {
    Write-Error "docker-compose nao encontrado: $compose"
}

Write-Host "Subindo Qdrant em http://127.0.0.1:6333 ..."
docker compose -f $compose up qdrant -d

Start-Sleep 3
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:6333/" -UseBasicParsing -TimeoutSec 5
    Write-Host "Qdrant OK (status $($r.StatusCode))"
} catch {
    Write-Warning "Qdrant ainda iniciando ou Docker indisponivel: $($_.Exception.Message)"
}
