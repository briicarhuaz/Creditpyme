<#
.SYNOPSIS
  Inicia CreditPyme sobre la base de DEMOSTRACIÓN (creditpyme_demo) en http://127.0.0.1:8001/app/.

.DESCRIPTION
  No modifica .env ni usa la base de desarrollo: sobrescribe DATABASE_URL solo para este
  proceso, con las credenciales de PostgreSQL del .env. Activa la tarea automática de cortes
  (900 s), que al iniciar recupera los ciclos vencidos. Detener con Ctrl+C.
  Requiere haber ejecutado sembrar_demo.py.
#>
param([int]$Puerto = 8001)
$ErrorActionPreference = "Stop"
$backend = Resolve-Path (Join-Path $PSScriptRoot "..\..\backend")
$python = Join-Path $backend ".venv\Scripts\python.exe"
$url = & $python -c "from sqlalchemy.engine import make_url; from app.config import url_base_datos; print(make_url(url_base_datos()).set(database='creditpyme_demo').render_as_string(hide_password=False))" 2>$null
if (-not $url -or $url -notmatch '/creditpyme_demo$') { throw "No se pudo construir la URL de creditpyme_demo" }
$env:DATABASE_URL = $url
$env:CREDITPYME_CORTES_INTERVALO_SEGUNDOS = "900"
Write-Host "CreditPyme DEMO en http://127.0.0.1:$Puerto/app/ (base creditpyme_demo)"
Push-Location $backend
try { & $python -B -m uvicorn app.main:crear_app --factory --host 127.0.0.1 --port $Puerto --no-access-log }
finally { Pop-Location; Remove-Item Env:DATABASE_URL, Env:CREDITPYME_CORTES_INTERVALO_SEGUNDOS -ErrorAction SilentlyContinue }
