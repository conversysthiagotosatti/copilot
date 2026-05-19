<#
.SYNOPSIS
  Cria role/banco PostgreSQL para o copilot Cloud + Marketplace.
#>
[CmdletBinding()]
param(
    [string]$PostgresHost = "127.0.0.1",
    [int]$Port = 5432,
    [string]$SuperUser = "postgres",
    [string]$PostgresPassword = "",
    [string]$AppUser = "copilot",
    [string]$AppPassword = "copilot",
    [string]$AppDatabase = "copilot_cloud_marketplace"
)

$ErrorActionPreference = "Stop"
if (-not (Get-Command psql -ErrorAction SilentlyContinue)) {
    Write-Error "psql nao encontrado no PATH."
}

$env:PGPASSWORD = $PostgresPassword
$roleSql = @"
DO `$`$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '$AppUser') THEN
        CREATE ROLE $AppUser WITH LOGIN PASSWORD '$AppPassword';
    END IF;
END
`$`$;
"@
& psql -h $PostgresHost -p $Port -U $SuperUser -d postgres -v ON_ERROR_STOP=1 -c $roleSql
if ($LASTEXITCODE -ne 0) { throw "Falha ao criar role." }

$dbExists = (& psql -h $PostgresHost -p $Port -U $SuperUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$AppDatabase';").Trim()
if (-not $dbExists) {
    & psql -h $PostgresHost -p $Port -U $SuperUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $AppDatabase OWNER $AppUser ENCODING 'UTF8' TEMPLATE template0;"
}
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
Write-Host "Banco $AppDatabase pronto. Rode: python manage.py migrate" -ForegroundColor Green
