<#
.SYNOPSIS
  Restaura un respaldo de CreditPyme en una base de datos NUEVA.

.DESCRIPTION
  Comprueba el SHA-256 del archivo, crea -BaseDestino (debe no existir) y restaura el
  respaldo. Nunca sobrescribe una base existente: para volver a usar la restauración
  como base de desarrollo, detenga la API y cambie POSTGRES_DB en .env (decisión manual).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File database\scripts\restaurar.ps1 -Archivo respaldos\creditpyme_creditpyme_20261127T120000Z.dump -BaseDestino creditpyme_restaurada
#>
param(
  [Parameter(Mandatory = $true)][string]$Archivo,
  [Parameter(Mandatory = $true)][string]$BaseDestino,
  [string]$Contenedor = "creditpyme-postgres"
)
$ErrorActionPreference = "Stop"
if ($BaseDestino -notmatch '^[a-z][a-z0-9_]{2,62}$') { throw "Nombre de base destino inválido: '$BaseDestino'" }
$Archivo = (Resolve-Path $Archivo).Path
$firma = "$Archivo.sha256"
if (-not (Test-Path $firma)) { throw "Falta ${firma}: no se restaura un respaldo sin verificar su integridad" }
$esperado = ((Get-Content $firma -TotalCount 1) -split '\s+')[0].ToLower()
$real = (Get-FileHash -Algorithm SHA256 $Archivo).Hash.ToLower()
if ($esperado -ne $real) { throw "El SHA-256 no coincide: el respaldo está dañado o fue modificado" }

function Invoke-Sql([string]$base, [string]$sql) {
  # La consulta va por la entrada estándar: PowerShell 5.1 altera las comillas de los argumentos.
  $salida = $sql | & docker exec -i $Contenedor sh -c "psql -U `"`$POSTGRES_USER`" -d $base -At -v ON_ERROR_STOP=1" 2>&1
  if ($LASTEXITCODE -ne 0) { throw "Falló la consulta en ${base}: $($salida -join ' ')" }
  return ($salida | Out-String).Trim()
}
$existe = Invoke-Sql "postgres" "select 1 from pg_database where datname = '$BaseDestino'"
if ($LASTEXITCODE -ne 0) { throw "No se pudo consultar PostgreSQL: $existe" }
if ($existe -eq "1") { throw "La base '$BaseDestino' ya existe. Este script solo restaura en una base nueva." }

$tmp = "/tmp/restaurar_" + [IO.Path]::GetFileName($Archivo)
& docker cp $Archivo "${Contenedor}:$tmp" | Out-Null
if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el archivo al contenedor" }
try {
  $salida = & docker exec $Contenedor sh -c "createdb -U `"`$POSTGRES_USER`" $BaseDestino && set -o pipefail; pg_restore --no-owner --no-privileges -f - $tmp | grep -v 'SET (pg_attver=' | psql -U `"`$POSTGRES_USER`" -d $BaseDestino -q -v ON_ERROR_STOP=1 >/dev/null" 2>&1
  if ($LASTEXITCODE -ne 0) { throw "Falló la restauración: $($salida -join "`n")" }
} finally { & docker exec $Contenedor sh -c "rm -f $tmp" 2>&1 | Out-Null }
$version = Invoke-Sql $BaseDestino "select version_num from alembic_version"
[pscustomobject]@{ base = $BaseDestino; archivo = $Archivo; sha256 = $real; version_esquema = $version } | ConvertTo-Json -Compress
