# Preparación del despliegue (sin ejecutar)

**Estado:** preparado y ensayado en local el 28/11/2026, rama `hito2-auditoria-continuacion`. **No se ha desplegado, no se ha fusionado con `main` y no se ha operado sobre ninguna base remota.** Cada paso que requiere una cuenta o una autorización está marcado como «tú».

## 1. Arquitectura elegida

```
Navegador ──HTTPS──► Render (Free, Virginia) ──TLS──► Neon PostgreSQL (Free, AWS us-east-1)
                     1 proceso uvicorn                 base «creditpyme», esquema Alembic 0006
                     /app/  frontend estático           imágenes en la tabla medio_imagen
                     /auth, /plataforma, /negocio, /cliente, /medios  API
                     tarea de cortes cada 900 s (y al arrancar)
Equipo del equipo ──► respaldo.ps1 -UrlArchivo (diario, Programador de tareas) ──► Neon
```

- Mismo origen para el frontend y la API: no hace falta CORS (`CREDITPYME_CORS_ORIGENES` vacío) y el frontend usa `location.origin` en `/app/`.
- Se mantienen Render y Neon. Siguen siendo gratuitos y sin tarjeta, y el repositorio ya está adaptado a sus límites: imágenes en PostgreSQL y migraciones al arrancar. Las alternativas (Azure for Students, Railway) siguen descritas en [`alojamiento.md`](alojamiento.md).

## 2. Límites de los planes gratuitos y riesgos

Comprobados el 28/11/2026 en [Render FAQ](https://render.com/docs/faq), [Render: free tier](https://render.com/articles/platforms-with-a-real-free-tier-for-developers-in-2026), [Render: costos](https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses), [Neon: límites Free](https://neon.com/faqs/free-plan-limits-and-quotas) y [Neon: planes](https://neon.com/docs/introduction/plans). Pueden cambiar: hay que confirmarlos el día del despliegue.

| Límite | Efecto en CreditPyme | Mitigación |
|---|---|---|
| Render Free se suspende tras 15 min sin tráfico y tarda ≈ 1 min en despertar | Primera visita lenta. La tarea de cortes no corre mientras duerme | Los cortes se recuperan al arrancar, sin duplicar ni reescribir históricos (`test_reinicio_tardio_recupera_ciclos_sin_alterar_historicos`, `test_ejecuciones_simultaneas_de_varios_procesos_no_duplican`). Abrir la URL un minuto antes de una exposición. La mora se calcula a la fecha del corte, no a la de generación |
| 750 h/mes de instancia por espacio de trabajo; una sola instancia | Basta para un servicio. Al agotarse, el servicio se suspende hasta el mes siguiente | No crear otros servicios Free en la misma cuenta |
| Disco efímero, sin disco persistente en Free | Archivos locales perdidos en cada despliegue o reinicio | Imágenes en PostgreSQL (`CREDITPYME_MEDIOS=bd`); comprobado en el ensayo reiniciando con un directorio vacío |
| Neon Free: 1 GB por proyecto | Las imágenes (≤ 2 MiB) consumen espacio. Al llegar al tope, fallan las escrituras que aumentan el almacenamiento, sin pérdida de datos | Vigilar el uso en el panel de Neon |
| Neon Free: 100 CU-h/mes; suspensión tras 5 min sin consultas | La primera consulta tras la suspensión tarda un poco más. Mientras Render está despierto, su comprobación de salud y la tarea de cortes mantienen activo Neon | **No** usar un «pinger» externo que mantenga Render despierto 24/7: consumiría la cuota de CU-h de Neon |
| Neon Free: solo **6 h** de restauración instantánea | No hay respaldo histórico gestionado | Respaldo diario propio con `respaldo.ps1 -UrlArchivo`, con verificación por restauración y retención de 14 días (sección 5) |
| Versión de PostgreSQL | El `pg_dump` del contenedor local es la 16: no puede volcar un servidor 17 | **Crear el proyecto de Neon con PostgreSQL 16**, o usar un contenedor de respaldo de la misma versión que Neon |
| Proxy de Render | La IP del cliente llega en `X-Forwarded-For` | La API la toma desde la derecha (`CREDITPYME_SALTOS_PROXY=1`). El número de proxies se verifica tras el primer despliegue (sección 6, paso 7) |
| Límite de intentos en memoria | Con un solo proceso es correcto; se reinicia al despertar | Aceptable en Free. En un plan con varias instancias habría que llevarlo a la base de datos |

## 3. Cambios preparados en esta rama

| Área | Cambio | Prueba |
|---|---|---|
| Cabeceras | CSP sin scripts en línea (Google Fonts permitido; Cloudinary solo si se configura), `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`; HSTS solo en producción. Se mantienen `nosniff` y `no-store` | `test_preparacion_despliegue.py`; ensayo en navegador sin violaciones de CSP y con las fuentes cargadas |
| IP del cliente | Se quitan `--proxy-headers` y `FORWARDED_ALLOW_IPS="*"`: con ellos uvicorn 0.54 usa la **primera** entrada de `X-Forwarded-For`, que el cliente puede falsificar para esquivar el límite de intentos por IP. La API toma la entrada correspondiente al proxy desde la derecha | 7 casos de selección y una prueba que verifica la IP real en la auditoría pese a una cabecera falsificada |
| Producción | Documentación de la API oculta, sin CORS, imágenes en BD, primer administrador por variables con cambio obligatorio y cerrojo consultivo | Pruebas existentes y el ensayo |

## 4. Ensayo local del despliegue (28/11/2026)

Contenedor PostgreSQL 16 desechable y vacío (como Neon) y la API con el mismo `startCommand` y variables equivalentes a `render.yaml` (`DATABASE_URL` con prefijo `postgres://`).

1. Arranque: `alembic upgrade head` de 0001 a 0006 sobre la base vacía; cuenta inicial creada; cortes ejecutados al iniciar.
2. `/salud` devuelve 0006; `/` redirige a `/app/`; `/docs` y `/openapi.json` responden 404; cabeceras completas, incluido HSTS.
3. Navegador (Edge):
   - Cambio obligatorio de la clave inicial y afiliación de un negocio con su administrador.
   - Primer acceso del administrador del negocio, producto con imagen y detalle.
   - Recorrido de panel, clientes, venta, pagos y estados: **0 violaciones de CSP, 0 errores de JavaScript, Inter y Manrope cargadas**.
4. Redespliegue simulado (proceso nuevo con un directorio de medios vacío):
   - La imagen sigue sirviéndose (200, `image/png`, 827 bytes).
   - La cuenta inicial no se duplica: se ignoran las variables y se advierte en el registro que conviene retirarlas.
   - La migración no se vuelve a aplicar.
5. Respaldo remoto con `respaldo.ps1 -UrlArchivo`: volcado, SHA-256 y verificación por restauración con **15 tablas iguales**; la URL no aparece en el registro.
6. El contenedor y los datos del ensayo son temporales y se eliminan al terminar.

No se probó en local: TLS hacia Neon (`sslmode=require`, que psycopg admite), el proxy real de Render, la suspensión y el despertar reales, ni los límites de cuota.

## 5. Respaldos y restauración

- **Diario (tú, una vez):** guardar la URL de Neon en un archivo fuera de Git (por ejemplo `C:\Users\<usuario>\creditpyme-neon.url`) y añadir una segunda tarea del Programador de tareas:
  `powershell -NoProfile -ExecutionPolicy Bypass -File <repo>\database\scripts\respaldo.ps1 -UrlArchivo C:\Users\<usuario>\creditpyme-neon.url -Etiqueta neon -Registro <repo>\respaldos\respaldo-neon.log`
  Requiere Docker Desktop en marcha (usa el contenedor `creditpyme-postgres` como herramienta) y PostgreSQL 16 en Neon.
- **Restaurar:** `restaurar.ps1 -Archivo <dump> -BaseDestino <base nueva>` siempre en una base nueva; nunca sobrescribe. Para volver a producción: crear una base o rama nueva en Neon, restaurarla y cambiar `DATABASE_URL` en Render.
- **Dentro de las 6 h:** restauración instantánea o creación de rama desde un instante anterior en el panel de Neon.

## 6. Procedimiento de despliegue (pendiente de tu aprobación)

1. **Tú:** aprobar la rama a desplegar (fusionar con `main` o desplegar `hito2-auditoria-continuacion`).
2. **Tú (Neon):** crear el proyecto `creditpyme` con **PostgreSQL 16**, región AWS us-east-1, y copiar la cadena de conexión `postgresql://…?sslmode=require`. No compartirla en el chat.
3. **Tú (Render):** *New → Blueprint*, repositorio `briicarhuaz/Creditpyme` y la rama aprobada. Completar en el panel:
   - `DATABASE_URL`: la cadena de Neon.
   - `CREDITPYME_ADMIN_EMAIL`: correo real del administrador.
   - `CREDITPYME_ADMIN_CLAVE_INICIAL`: clave temporal de 10 o más caracteres.
   - El secreto JWT lo genera Render.
4. *Apply*. Con `healthCheckPath: /salud`, Render solo debería dirigir tráfico a la versión nueva cuando `/salud` responde; si la migración o el arranque fallan, el despliegue queda como fallido. Confirmar este comportamiento en el panel durante el primer despliegue.
5. Comprobar `https://<servicio>.onrender.com/salud` → `{"estado":"ok","base_datos":"ok","version_esquema":"0006"}` y las cabeceras (`curl -sI https://<servicio>.onrender.com/app/`).
6. **Tú:** ingresar como Plataforma con la clave temporal, cambiarla y **retirar `CREDITPYME_ADMIN_CLAVE_INICIAL` y `CREDITPYME_ADMIN_EMAIL`** del panel.
7. **Verificar `CREDITPYME_SALTOS_PROXY`:** hacer un inicio de sesión fallido con un correo inventado y revisar en la base el campo `ip` de la auditoría `LOGIN_FALLIDO`.
   - Si muestra tu IP pública, el valor 1 es correcto.
   - Si muestra una IP de la infraestructura de Render, subirlo a 2.
   - Con autorización, puedo hacer esta consulta de solo lectura.
8. **Tú:** programar el respaldo diario de Neon (sección 5) y ejecutar uno manual para comprobarlo.
9. Registrar la URL pública. No cargar `sembrar_demo.py`: se niega a ejecutarse con `CREDITPYME_ENTORNO=produccion` o contra un host remoto.

**Dominio:** el subdominio `*.onrender.com` incluye HTTPS. Un dominio propio es opcional; requiere registrarlo y crear un CNAME (fuera del alcance gratuito).

## 7. Reversión

| Situación | Acción |
|---|---|
| El despliegue nuevo no arranca | Render mantiene la versión anterior; corregir y volver a desplegar |
| La versión nueva arranca pero falla funcionalmente | Panel de Render → *Events* → *Rollback* al despliegue anterior; si el plan no lo ofrece, desplegar manualmente el commit anterior («Deploy a specific commit»). Solo es seguro si el despliegue nuevo **no** aplicó una migración: las migraciones avanzan y el código anterior no conoce el esquema nuevo |
| Despliegue con migración nueva | Antes de desplegar, ejecutar un respaldo de Neon. Si hay que revertir: restaurar el respaldo en una base o rama nueva de Neon, apuntar `DATABASE_URL` a ella y hacer *Rollback* del código |
| Datos dañados por una operación reciente (< 6 h) | Rama de Neon desde un instante anterior y cambio de `DATABASE_URL` |
| Credenciales expuestas | Rotar la contraseña en Neon y actualizar `DATABASE_URL`; regenerar `CREDITPYME_JWT_SECRETO` (cierra todas las sesiones) |
| Retirar la publicación | Suspender el servicio en Render; Neon conserva los datos |

## 8. Separación entre pruebas y producción

- Las pruebas usan `creditpyme_pruebas` y contenedores locales; la prueba de respaldos exige un contenedor local único y verificado.
- Los datos ficticios solo existen en `creditpyme_demo` y `sembrar_demo.py` se niega a ejecutarse en producción o contra un host remoto.
- La aplicación no contiene cuentas, correos ni claves de demostración.
- Los secretos viven solo en los paneles de Render y Neon (`sync: false`, `generateValue`) y en un archivo local fuera de Git para el respaldo. `.env` está excluido por la lista blanca de `.gitignore`.
