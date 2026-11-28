$ErrorActionPreference = 'Stop'
$repo = 'C:\Users\User\Documents\Finanza\Creditpyme'
$salida = Join-Path $repo 'docs\auditorias\2026-11-28'
$nombre = 'creditpyme-auditoria-20261128'
if ((docker ps -a --format '{{.Names}}') -contains $nombre) { throw 'El contenedor de auditoría ya existe; no se sobrescribe.' }
$clave = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
$env:POSTGRES_PASSWORD = $clave
docker run --pull never --detach --name $nombre --label creditpyme.audit=2026-11-28 --publish 127.0.0.1:55439:5432 --tmpfs /var/lib/postgresql/data:rw --env POSTGRES_PASSWORD --env POSTGRES_USER=auditor --env POSTGRES_DB=creditpyme_pruebas postgres:16-alpine
if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el contenedor aislado.' }
$env:TEST_DATABASE_URL = 'postgresql+psycopg://auditor:' + $clave + '@127.0.0.1:55439/creditpyme_pruebas'
$env:DATABASE_URL = 'postgresql+psycopg://auditor:' + $clave + '@127.0.0.1:55439/creditpyme_auditoria_pruebas'
$env:CREDITPYME_ENTORNO = 'pruebas'
$env:CREDITPYME_INTEGRACION_OBLIGATORIA = '1'
$env:CREDITPYME_CORTES_INTERVALO_SEGUNDOS = '0'
$env:CLOUDINARY_URL = ''
$env:CREDITPYME_ADMIN_EMAIL = ''
$env:CREDITPYME_ADMIN_CLAVE_INICIAL = ''
$env:CREDITPYME_MEDIOS = 'bd'
$env:CREDITPYME_JWT_SECRETO = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
$env:NODE_PATH = 'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\node\node_modules'
$env:CREDITPYME_EVIDENCIAS = Join-Path $salida 'evidencias\suite-3ab'
$env:CREDITPYME_EVIDENCIAS_3C = Join-Path $salida 'evidencias\suite-3cd'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:AUDIT_OUTPUT = $salida
$env:AUDIT_MODE = 'extract'
Set-Location (Join-Path $repo 'backend')
& '.\.venv\Scripts\python.exe' -B (Join-Path $salida 'herramientas\entorno.py')
if ($LASTEXITCODE -ne 0) { throw 'Falló la preparación.' }
$temporalSuite = Join-Path $env:TEMP ('creditpyme-auditoria-suite-' + [Guid]::NewGuid().ToString('N'))
$xmlSuite = Join-Path $salida 'evidencias\suite.xml'
# El test de respaldos tiene el contenedor original fijado: no se vuelve a ejecutar
# automáticamente. Probar el script con -Contenedor creditpyme-auditoria-20261128.
& '.\.venv\Scripts\python.exe' -B -m pytest -q -p no:cacheprovider --ignore=tests/integracion/test_respaldos.py --basetemp $temporalSuite --junitxml $xmlSuite *> (Join-Path $salida 'evidencias\suite.log')
$codigo = $LASTEXITCODE
Write-Output ('Resultado pytest: ' + $codigo)
$env:AUDIT_MODE = 'serve'
& '.\.venv\Scripts\python.exe' -B (Join-Path $salida 'herramientas\entorno.py')
