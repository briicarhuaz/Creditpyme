# Entorno público aislado de Hito 2

URL: <https://creditpyme-hito2-pruebas.onrender.com/app/>.

El servicio independiente `creditpyme-hito2-pruebas` utiliza Render Free en Virginia y
la rama `hito2-auditoria-continuacion`. Su configuración reproducible está en
[`render-pruebas.yaml`](../../render-pruebas.yaml); el archivo es una referencia del
servicio creado manualmente, no una vinculación con el Blueprint anterior.
Los despliegues automáticos permanecen deshabilitados.

Neon: proyecto nuevo `creditpyme-hito2-pruebas`, PostgreSQL 16, AWS us-east-1,
base `creditpyme`, esquema Alembic `0006`. Se utiliza la conexión directa con
`sslmode=require&channel_binding=require`, comprobada con TLS activo en el cliente.
Las imágenes se almacenan en PostgreSQL. No se importaron datos anteriores.

La cadena de proxies debe verificarse en el alojamiento real. Con un salto se
observó una dirección interna de Render; con dos, una dirección de Cloudflare.
La configuración de pruebas selecciona tres saltos desde la derecha. El criterio
de aceptación es que la auditoría conserve la IP pública real aun cuando el
cliente envíe valores falsos en `X-Forwarded-For`. No usar la primera entrada
arbitraria ni `FORWARDED_ALLOW_IPS="*"`. Revisar el ajuste si cambia la infraestructura.

La cuenta inicial obliga a cambiar la contraseña. Tras el cambio se retiran las
dos variables de arranque; las contraseñas y el secreto JWT no se versionan.
Todas las cuentas y operaciones de esta instancia son datos ficticios de prueba.

El equipo de validación tiene una tarea nueva de Windows,
`CreditPyme-Hito2-Pruebas-Respaldo-20261128`, diariamente a las 18:30 de Lima.
El volcado usa un archivo de conexión protegido fuera del repositorio, verifica
la restauración en un contenedor exclusivo y conserva 14 días de archivos con SHA-256.
El auxiliar rechaza otro host de Neon, una conexión sin TLS, otro contenedor o
un cambio del script verificado. Las restauraciones son exclusivamente locales
y rechazan bases existentes. La tarea necesita sesión Windows iniciada y Docker
Desktop disponible; no cubre la pérdida del equipo y no constituye alta disponibilidad.

Render Free puede suspender el servicio tras 15 minutos sin tráfico. Los cortes
se recuperan al arrancar y la consulta de mora usa la fecha real del servidor.
No hay garantía de ejecución puntual durante la suspensión. No se configuraron
servicios de pago ni un monitor que mantenga artificialmente despierto el servicio.
Los recursos antiguos y las dos ramas `main` (Git y Neon) quedan fuera de este entorno.

Las evidencias de navegador, cálculos independientes, persistencia y restauración
se conservan localmente en `docs/auditorias/despliegue-nube-2026-11-28/evidencias/`,
excluidas de Git. No contienen credenciales. Este documento no modifica el informe académico.
