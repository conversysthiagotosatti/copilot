# Reinicia o cloud-copilot-service (uvicorn) na porta informada.



param(

    [int]$Port = 8020

)



$ErrorActionPreference = "Stop"

Import-Module NetTCPIP -ErrorAction SilentlyContinue

$serviceDir = Split-Path $PSScriptRoot -Parent

$py = Join-Path $serviceDir ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {

    Write-Error "Python venv nao encontrado: $py"

}



function Test-PortListener {

    param([int]$p)

    $conns = @(Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue)

    if (-not $conns) { return $false }

    foreach ($c in $conns) {

        $procId = $c.OwningProcess

        if ($procId -le 0) { return $true }

        try {

            Get-Process -Id $procId -ErrorAction Stop | Out-Null

            return $true

        } catch {

            # PID morto com socket preso (fantasma) — nao conta como listener ativo
            return $false

        }

    }

    return $false

}



function Test-PortGhost {

    param([int]$p)

    $conns = @(Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue)

    foreach ($c in $conns) {

        $procId = $c.OwningProcess

        if ($procId -le 0) { return $true }

        try {

            Get-Process -Id $procId -ErrorAction Stop | Out-Null

            return $false

        } catch {

            return $true

        }

    }

    return $false

}



function Find-FreePort {

    param([int[]]$candidates)

    foreach ($p in $candidates) {

        if (Test-PortGhost $p) {

            Write-Warning "Porta $p em estado fantasma (PID morto). Pulando..."

            continue

        }

        if (-not (Test-PortListener $p)) {

            return $p

        }

    }

    return $null

}



& (Join-Path $PSScriptRoot "stop_dev.ps1")

Start-Sleep -Seconds 2



if (Test-PortGhost $Port) {

    Write-Warning "Porta $Port fantasma (PID morto, socket preso em 0.0.0.0). Use porta alternativa."

    $Port = $null

}

if ($null -eq $Port -or (Test-PortListener $Port) -or (Test-PortGhost $Port)) {

    if (Test-PortGhost $Port) {

        Write-Warning "Porta $Port ainda fantasma - ignorando."

    } elseif (Test-PortListener $Port) {

        Write-Warning "Porta $Port em uso."

    }

    $alt = Find-FreePort -candidates @(8022, 8023, 8024, 8021)

    if ($null -eq $alt) {

        Write-Error "Nenhuma porta livre entre 8021-8024. Reinicie o Windows para liberar 8020."

    }

    Write-Host "Usando porta alternativa: $alt"

    $Port = $alt

}



$envFile = Join-Path $serviceDir ".env"

if (Test-Path $envFile) {

    $match = Select-String -Path $envFile -Pattern "^QDRANT_MODE=(.+)$" | Select-Object -First 1

    if ($match -and $match.Matches.Groups[1].Value.Trim() -eq "server") {

        Write-Host "QDRANT_MODE=server - subindo Qdrant Docker..."

        & (Join-Path $PSScriptRoot "start_qdrant.ps1")

    }

}



$portFile = Join-Path $serviceDir "data\dev_server_port.txt"

New-Item -ItemType Directory -Force -Path (Split-Path $portFile) | Out-Null

Set-Content -Path $portFile -Value $Port -Encoding utf8



Write-Host "Subindo uvicorn em http://127.0.0.1:$Port ..."

Write-Host "Playground: http://127.0.0.1:$Port/playground"



$uvicornArgs = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port", "--workers", "1")

Start-Process -FilePath $py -ArgumentList $uvicornArgs -WorkingDirectory $serviceDir -WindowStyle Normal



Write-Host "Porta gravada em data\dev_server_port.txt"


