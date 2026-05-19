<#
.SYNOPSIS
  Cria .venv (Python 3.12) e instala dependencias — sem Docker.
#>
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    Write-Error "Launcher 'py' nao encontrado. Instale Python 3.12+."
}

Write-Host "Criando .venv com Python 3.12..." -ForegroundColor Cyan
py -3.12 -m venv .venv

$py = Join-Path $Root ".venv\Scripts\python.exe"
& $py -m pip install -U pip
& $py -m pip install -r requirements.txt

Write-Host "Pronto. Ative com:" -ForegroundColor Green
Write-Host "  .\.venv\Scripts\Activate.ps1"
