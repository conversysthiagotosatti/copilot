<#
.SYNOPSIS
  Cria usuario administrador do Django para o painel /admin/
#>
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

$py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Error "Ative a venv antes: .\scripts\setup-venv.ps1"
}

Write-Host "Criar superusuario (login do painel /admin/):" -ForegroundColor Cyan
& $py manage.py createsuperuser
