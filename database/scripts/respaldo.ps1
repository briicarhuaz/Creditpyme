<#
.SYNOPSIS
  Respaldo de PostgreSQL de CreditPyme con verificación de restauración y retención.

.DESCRIPTION
  1. pg_dump en formato personalizado (-Fc) dentro del contenedor: las credenciales
     no salen del contenedor ni aparecen en la línea de comandos del equipo.
  2. Copia el archivo a -Destino y calcula su SHA-256 (archivo .sha256 al lado).
  3. Verifica: restaura en una base temporal creditpyme_verif_<fecha>, compara la
     cantidad de filas de cada tabla y la versión de Alembic con el origen y elimina
     la base temporal (siempre, aunque falle).
  4. Retención: borra en -Destino solo archivos creditpyme_*.dump/.sha256 con más de
     -RetencionDias días. Nunca borra el respaldo recién creado ni otros archivos.
  5. Con -Registro anota OK, ERROR u OMITIDO (otra ejecución en curso, salida 2) con fecha.

  Solo lee la base de origen. Compatible con Windows PowerShell 5.1.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File database\scripts\respaldo.ps1
  powershell -ExecutionPolicy Bypass -File database\scripts\respaldo.ps1 -BaseDatos creditpyme_pruebas -Destino C:\tmp\r
#>
param(
  [string]$BaseDatos = "",
  [string]$Destino = "",
  [ValidateRange(1, 3650)][int]$RetencionDias = 14,
  [string]$Contenedor = "creditpyme-postgres",
  [switch]$SinVerificar,
  [string]$Registro = ""
)
$ErrorActionPreference = "Stop"
function Write-Registro([string]$estado, [string]$detalle) {
  if (-not $Registro) { return }
  $dir = Split-Path -Parent $Registro
  if ($dir) { New-Item -ItemType Directory -Force $dir | Out-Null }
  Add-Content -Path $Registro -Encoding utf8 -Value ("{0} {1} {2}" -f (Get-Date).ToString("yyyy-MM-ddTHH:mm:sszzz"), $estado, $detalle)
}
# Un solo respaldo a la vez (también entre la tarea programada y una ejecución manual).
$mutex = New-Object System.Threading.Mutex($false, "Global\CreditPymeRespaldo")
$adquirido = $false
try { $adquirido = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $adquirido = $true }
if (-not $adquirido) {
  Write-Registro "OMITIDO" "Ya hay un respaldo en ejecución."
  [Console]::Error.WriteLine("Ya hay un respaldo en ejecución; se omite esta ejecución.")
  exit 2
}
try {
$raiz = Resolve-Path (Join-Path $PSScriptRoot "..\..")
if (-not $Destino) { $Destino = Join-Path $raiz "respaldos" }
if (-not $BaseDatos) {
  $env_ = Join-Path $raiz ".env"
  if (Test-Path $env_) {
    $linea = Get-Content $env_ | Where-Object { $_ -match '^\s*POSTGRES_DB\s*=' } | Select-Object -First 1
    if ($linea) { $BaseDatos = ($linea -split '=', 2)[1].Trim().Trim('"').Trim("'") }
  }
}
if ($BaseDatos -notmatch '^[A-Za-z0-9_]+$') { throw "Nombre de base de datos inválido o ausente: '$BaseDatos'" }

function Invoke-Contenedor([string]$comando) {
  # El comando se ejecuta con sh dentro del contenedor; $POSTGRES_USER se expande allí.
  $salida = & docker exec $Contenedor sh -c $comando 2>&1
  if ($LASTEXITCODE -ne 0) { throw "Falló en el contenedor ($LASTEXITCODE): $comando`n$($salida -join "`n")" }
  return $salida
}
function Get-Conteos([string]$base) {
  $sql = "select string_agg(format('%s=%s', c.relname, (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from public.%I', c.relname), false, true, '')))[1]::text), ';' order by c.relname) from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind = 'r'"
  # La consulta va por la entrada estándar: PowerShell 5.1 altera las comillas de los argumentos.
  $salida = $sql | & docker exec -i $Contenedor sh -c "psql -U `"`$POSTGRES_USER`" -d $base -At -v ON_ERROR_STOP=1" 2>&1
  if ($LASTEXITCODE -ne 0) { throw "No se pudieron contar las filas de ${base}: $($salida -join ' ')" }
  $texto = ($salida | Out-String).Trim()
  if ($texto -notmatch '^alembic_version=\d+(;[a-z_]+=\d+)+$') { throw "Conteo inesperado en ${base}: $texto" }
  return $texto
}

$sello = (Get-Date).ToUniversalTime().ToString("yyyyMMdd'T'HHmmss'Z'")
$nombre = "creditpyme_${BaseDatos}_$sello.dump"
$tmp = "/tmp/$nombre"
New-Item -ItemType Directory -Force $Destino | Out-Null
$archivo = Join-Path $Destino $nombre
$inicio = Get-Date

Invoke-Contenedor "pg_dump -U `"`$POSTGRES_USER`" -d $BaseDatos -Fc --no-owner --no-privileges -f $tmp" | Out-Null
try {
  & docker cp "${Contenedor}:$tmp" $archivo | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el respaldo desde el contenedor" }
} finally { Invoke-Contenedor "rm -f $tmp" | Out-Null }
$hash = (Get-FileHash -Algorithm SHA256 $archivo).Hash.ToLower()
Set-Content -Path "$archivo.sha256" -Value "$hash  $nombre" -Encoding ascii

$verificacion = "omitida"
if (-not $SinVerificar) {
  $temporal = "creditpyme_verif_" + $sello.ToLower()
  $tmpRest = "/tmp/verif_$nombre"
  try {
    & docker cp $archivo "${Contenedor}:$tmpRest" | Out-Null
    Invoke-Contenedor "createdb -U `"`$POSTGRES_USER`" $temporal" | Out-Null
    Invoke-Contenedor "pg_restore -U `"`$POSTGRES_USER`" -d $temporal --no-owner --no-privileges --exit-on-error $tmpRest" | Out-Null
    $origen = Get-Conteos $BaseDatos
    $copia = Get-Conteos $temporal
    if ($origen -ne $copia) { throw "La restauración no coincide con el origen.`nOrigen: $origen`nCopia:  $copia" }
    $verificacion = "ok ($(($copia -split ';').Count) tablas con el mismo número de filas)"
  } finally {
    & docker exec $Contenedor sh -c "rm -f $tmpRest; dropdb -U `"`$POSTGRES_USER`" --if-exists $temporal" 2>&1 | Out-Null
  }
}

$limite = (Get-Date).AddDays(-$RetencionDias)
$borrados = @(Get-ChildItem -Path $Destino -File | Where-Object {
    $_.Name -match '^creditpyme_[A-Za-z0-9_]+_\d{8}T\d{6}Z\.dump(\.sha256)?$' -and
    $_.LastWriteTime -lt $limite -and $_.FullName -ne $archivo -and $_.FullName -ne "$archivo.sha256"
  })
$borrados | Remove-Item -Force

$resultado = [pscustomobject]@{
  archivo = $archivo; bytes = (Get-Item $archivo).Length; sha256 = $hash; base = $BaseDatos
  verificacion = $verificacion; retencion_dias = $RetencionDias; eliminados = $borrados.Count
  segundos = [math]::Round(((Get-Date) - $inicio).TotalSeconds, 1)
} | ConvertTo-Json -Compress
Write-Registro "OK" $resultado
$resultado
} catch {
  Write-Registro "ERROR" (($_ | Out-String) -replace '\s+', ' ').Trim()
  throw
} finally {
  if ($adquirido) { $mutex.ReleaseMutex() }
  $mutex.Dispose()
}