# Cria venv Python 3.12 e instala dependencias do cloud-copilot-service
# Pode ser executado de qualquer diretorio (usa o caminho do script).
$ErrorActionPreference = "Stop"

# Raiz do servico = pasta pai de "scripts" (cloud-copilot-service)
$Root = Split-Path $PSScriptRoot -Parent
$MainPy = Join-Path $Root "app\main.py"
if (-not (Test-Path $MainPy)) {
    throw "app\main.py nao encontrado em $Root. Execute este script a partir de cloud-copilot-service\scripts\"
}

Set-Location $Root
Write-Host ">> Diretorio do servico: $Root"

if (-not (Test-Path ".venv")) {
    Write-Host ">> Criando venv (py -3.12)..."
    py -3.12 -m venv .venv
}

$pip = Join-Path $Root ".venv\Scripts\pip.exe"
$python = Join-Path $Root ".venv\Scripts\python.exe"

Write-Host ">> Atualizando pip..."
& $python -m pip install --upgrade pip wheel

$Req = Join-Path $Root "requirements.txt"
if (-not (Test-Path $Req)) {
    throw "requirements.txt nao encontrado: $Req"
}
Write-Host ">> Instalando requirements.txt (pode demorar alguns minutos)..."
& $pip install -r $Req

$EnvExample = Join-Path $Root ".env.example"
$EnvFile = Join-Path $Root ".env"
if (-not (Test-Path $EnvFile)) {
    if (-not (Test-Path $EnvExample)) {
        throw ".env.example nao encontrado: $EnvExample"
    }
    Copy-Item $EnvExample $EnvFile
    Write-Host ">> .env criado a partir de .env.example"
}

Write-Host ""
Write-Host "Pronto. Para subir o servico:"
Write-Host "  cd `"$Root`""
Write-Host "  .\.venv\Scripts\Activate.ps1"
Write-Host "  python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8020"
Write-Host ""
Write-Host "Ou sem ativar a venv:"
Write-Host "  .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8020"
