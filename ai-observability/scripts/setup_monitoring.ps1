# Setup AI Observability stack (native binaries, no Docker)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent

Write-Host "=== AI Observability Setup ===" -ForegroundColor Cyan

# Python venv
$py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Creating venv..."
    python -m venv (Join-Path $Root ".venv")
    & (Join-Path $Root ".venv\Scripts\pip.exe") install -r (Join-Path $Root "requirements.txt")
}

# .env
$envFile = Join-Path $Root ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $Root ".env.example") $envFile
    Write-Host "Created .env from .env.example"
}

Write-Host ""
Write-Host "PostgreSQL: run infra/postgres/init.sql on your Postgres instance"
Write-Host "Prometheus: prometheus --config.file=$Root\infra\prometheus\prometheus.yml"
Write-Host "Loki:       loki -config.file=$Root\infra\loki\loki.yml"
Write-Host "Jaeger:     jaeger-all-in-one (UI http://127.0.0.1:16686)"
Write-Host "Grafana:    point provisioning to $Root\infra\grafana"
Write-Host ""
Write-Host "Start API:" -ForegroundColor Green
Write-Host "  cd $Root"
Write-Host "  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8030"
Write-Host ""
Write-Host "Swagger: http://127.0.0.1:8030/docs"
