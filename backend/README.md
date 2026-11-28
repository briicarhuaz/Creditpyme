# Backend (Hito 2)

> **Estado vigente:** ver [`docs/entrega/estado-actual.md`](../docs/entrega/estado-actual.md) (esquema 0006, rama `hito2-auditoria-continuacion`). Las secciones siguientes conservan el registro histórico de cada fase; las cifras de pruebas y la versión 0005 que mencionan corresponden a su fecha.
>
> **Estado:** implementadas con pruebas automatizadas la fase 1 (**motor financiero**), la fase 2A (**persistencia**: PostgreSQL 16, SQLAlchemy y Alembic), la fase 2B-1 (**API, autenticación y autorización**), la fase 2B-2 (**gestión administrativa y catálogo**) y la fase 2B-3 (**ventas, cronogramas, pagos, mora, cuenta corriente y cortes**). La corrección de cortes históricos requiere el esquema **0005**. Las fases 3A, 3B, 3C y 3D del frontend están integradas en `/app/`, incluidos pagos, mora, cuenta corriente y estados de cuenta.

## Aplicación web: fases 3A y 3B

Abrir **http://127.0.0.1:8000/app/** con el backend en ejecución y utilizar una cuenta válida existente. La aplicación sirve exclusivamente `frontend/`, conservando el prototipo del Hito 1. Detalles en [`frontend/README.md`](../frontend/README.md).

Contratos añadidos para esta integración:

- `POST /auth/logout`: incrementa la versión de credenciales y revoca las sesiones vigentes del usuario, incluso si usa clave temporal; audita MODIFICACION sin guardar tokens ni contraseñas.
- `POST /negocio/ventas/simulacion`: utiliza la misma preparación y el mismo motor que el registro, sin persistir una venta. El precio se toma del catálogo y el registro vuelve a validar bajo bloqueo.
- `GET /cliente/ventas` y `GET /cliente/ventas/{id}`: ventas y cronogramas exclusivamente de las fichas propias autorizadas. Las respuestas de venta incluyen moneda y condición original.
- `/app/`: archivos estáticos de la aplicación; no publica el repositorio ni secretos. CORS expone `Retry-After` para informar de la limitación de intentos.

No se modificó el motor financiero ni se necesitaron migraciones nuevas: desarrollo permanece en 0005. Validación de 3A/3B: **709 pruebas aprobadas**, incluidas las 702 anteriores, contratos nuevos y un recorrido de navegador con los tres perfiles y commits reales en la base aislada. Desarrollo no recibe los registros de prueba.

## Cortes históricos

`POST /negocio/cortes` y `python -m app.cli corte [--fecha-hora AAAA-MM-DDTHH:MM] [--id-negocio ID]` recuperan los ciclos vencidos desde el primer corte asignado a cada venta. El CLI interpreta la referencia en la zona local de cada negocio; la API usa el reloj del servidor. Los instantes se guardan en UTC y se comparan completos, incluidos segundos y microsegundos. La mora utiliza la fecha local del corte y el motor 30/360 existente.

- Cada venta conserva su calendario original (decisión del responsable del proyecto), sus vencimientos y su versión de tasas. Cambiar las condiciones afecta a ventas posteriores. Durante una transición pueden existir estados con distintas fechas de corte o pago; las obligaciones de cada calendario se presentan por separado. Calendarios que comparten corte, fecha de pago y moneda se consolidan en un estado.
- Se incluye una obligación si la venta ya existía al corte, corresponde al calendario y su vencimiento no supera la fecha de pago de ese ciclo. Un pago registrado **después** del instante de corte no elimina esa obligación del listado histórico. Un pago confirmado antes del corte o exactamente en él la excluye al reconstruirlo. No se utiliza el estado actual `PAGADA` para decidir la deuda histórica ni la mora cobrada posteriormente para calcular la mora al corte.
- Pagos, ventas, cambios de condición y cortes comparten el bloqueo del cliente. Se consulta nuevamente el historial después de adquirirlo. Si dos operaciones tienen exactamente el mismo instante, se conserva el orden transaccional: una fotografía confirmada antes del pago es inalterable. Con un pago posterior al corte, el resultado histórico coincide en ambos órdenes de bloqueo.
- `generados` devuelve los identificadores creados en orden cronológico por cliente; `existentes` y `sin_deuda` cuentan **ciclos**, no clientes. Los ciclos sin obligaciones exigibles no crean estados vacíos. Solo se procesan negocios y clientes actualmente activos, como en la implementación anterior; no se reconstruye su historial de activaciones.
- La UNIQUE de 0005 distingue cliente, corte, fecha de pago y moneda. Los estados previos conservan sus datos y `moneda=null`; la migración no deduce ni reescribe importes históricos. Una fotografía previa del mismo corte y fecha de pago se respeta y no se vuelve a generar. Si un estado antiguo ya era incorrecto, esta corrección no lo repara ni lo reemplaza automáticamente.
- Una obligación marcada como pagada sin su pago, un pago anterior a la venta o un calendario incompatible con la zona del negocio producen `409 HISTORIA_CORTE_INCONSISTENTE`: la transacción se revierte sin fabricar estados. Un cambio retroactivo de zona requiere revisión del historial.

La migración 0005 agrega la moneda del estado y amplía la restricción única; mantiene activos los triggers de inalterabilidad. Su bajada falla si ya existen varios calendarios para un mismo cliente e instante, porque el esquema anterior no puede representarlos. No se elimina información para permitir esa bajada.

Pruebas específicas: `tests/integracion/test_cortes_historicos.py`, `test_cortes.py`, `test_consistencia_2b3.py` y `test_migraciones.py`. La ejecución requiere la base aislada `creditpyme_pruebas`; activar `CREDITPYME_INTEGRACION_OBLIGATORIA=1` evita que la integración se omita por falta de PostgreSQL. La migración sobre desarrollo requiere autorización independiente. La recuperación se ejecuta mediante la API, el CLI o la tarea periódica opcional de la API (`CREDITPYME_CORTES_INTERVALO_SEGUNDOS`, entre 60 y 86400; 0 la desactiva y es el valor por defecto). La tarea se ejecuta al iniciar y luego en cada intervalo, con una transacción por negocio (los cerrojos de un negocio se liberan al terminarlo y el fallo de uno no revierte a los demás); un fallo se registra en el log `creditpyme.cortes` y se reintenta. Al ser idempotente, varias instancias o una ejecución simultánea con la API no duplican estados. Un reinicio tardío recupera los ciclos pendientes con la mora calculada a la fecha de cada corte y no reescribe los estados anteriores (`test_cortes_programados.py`). El resumen de cada ejecución se escribe en el log `creditpyme.cortes` (salida de uvicorn). Medición en `creditpyme_pruebas`: 300 clientes en un negocio, primera ejecución 3,8 s (600 estados), ejecuciones posteriores sin novedades 1,4 s; durante ese tiempo un pago de un cliente del mismo negocio espera el cerrojo.

## API (`app/main.py`, `app/api/`, `app/seguridad/`)

```bash
docker compose up -d                                   # desde la raíz
cd backend
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.cli crear-admin-plataforma --email soporte@creditpyme.pe   # pide la contraseña
.venv/Scripts/python -m uvicorn app.main:crear_app --factory --host 127.0.0.1 --port 8000
# http://127.0.0.1:8000/docs  (OpenAPI; no se publica con CREDITPYME_ENTORNO=produccion)
```

Variables de entorno (archivo `.env` de la raíz, plantilla en `.env.example`): `CREDITPYME_JWT_SECRETO` (obligatorio, ≥ 32 caracteres, sin valor por defecto), `CREDITPYME_JWT_MINUTOS` (30), `CREDITPYME_ENTORNO` (`desarrollo` / `pruebas` / `produccion`) y `CREDITPYME_CORS_ORIGENES`.

### Conectividad y CORS

El entorno local utiliza la API en `http://127.0.0.1:8000` y el servidor estático en el puerto 8731. Para el frontend se permiten únicamente los orígenes que figuren en la variable de entorno:

```dotenv
CREDITPYME_ENTORNO=desarrollo
CREDITPYME_CORS_ORIGENES=http://localhost:8731,http://127.0.0.1:8731
```

Un origen contiene esquema, host y puerto, sin ruta ni barra final. No se configura `/prototipo-v3/` como origen. Un valor vacío no habilita CORS; los comodines, `null`, credenciales y rutas se rechazan al iniciar. Cada entorno debe declarar su lista concreta; cuando exista un despliegue, se utilizará su origen HTTPS real en lugar de copiar la lista local. No se agregan dominios de producción supuestos ni se modifica `.env` desde el código.

Las cabeceras permitidas son `Authorization`, `Content-Type` e `Idempotency-Key`; los métodos son GET, POST, PUT, PATCH y DELETE. OPTIONS lo atiende el middleware. Se mantiene `allow_credentials=False`: la autenticación usa Bearer en la cabecera y no cookies. Un origen ajeno no obtiene `Access-Control-Allow-Origin`; una petición de preflight con origen, método o cabecera no permitidos recibe 400. CORS no sustituye la autenticación ni los permisos de los endpoints.

Pruebas: `tests/integracion/test_api_infraestructura.py` y `test_api_cors.py`. Esta última inicia Uvicorn en un puerto loopback temporal y verifica HTTP real, preflight de ventas, login de los tres perfiles, consultas autorizadas, rechazos 401/403 y una venta con repetición idempotente. Usa exclusivamente `creditpyme_pruebas`, dentro de la transacción reversible de la fixture; el servidor temporal se cierra al terminar. Las comprobaciones de desarrollo solo requieren `/salud`, `/docs`, `/openapi.json`, preflight y una ruta privada sin credenciales, sin crear datos de demostración.

Validación del cierre del 27/11/2026: 60 pruebas de cortes/migraciones, 33 de conectividad/CORS y batería completa de **702 pruebas aprobadas**, con integración obligatoria. El respaldo previo a la actualización de desarrollo se restauró en una base temporal y se compararon los registros de las 13 tablas; después se verificó la conservación de registros y la coincidencia entre modelos y migraciones en 0005. Los respaldos y logs operativos se conservan fuera de Git.

La siguiente fase está delimitada en el [plan de integración del frontend](../docs/arquitectura/plan-integracion-frontend.md). El prototipo no se ha modificado durante esta preparación.

La documentación completa de cada ruta está en `/docs`. Resumen:

| Grupo | Rutas | Perfil |
|---|---|---|
| Salud y acceso | `GET /salud`, `POST /auth/login` (públicos); `GET /auth/yo`, `POST /auth/cambiar-clave` | cualquiera |
| Negocios | `GET/POST /plataforma/negocios`, `GET/PATCH /plataforma/negocios/{id}`, `POST .../baja`, `POST .../reactivar`, `PUT .../administrador` | plataforma |
| Usuarios | `GET/POST /plataforma/usuarios`, `GET /plataforma/usuarios/{id}`, `POST .../desactivar`, `.../reactivar`, `.../restablecer-clave` | plataforma |
| Clientes | `GET /negocio/actual`; `GET/POST /negocio/clientes`, `GET/PATCH /negocio/clientes/{id}`, `POST .../desactivar`, `.../reactivar` | negocio |
| Portal del cliente | `POST /negocio/clientes/{id}/portal`, `.../portal/desactivar`, `.../portal/reactivar`, `.../portal/restablecer-clave` | negocio |
| Condiciones de crédito | `GET/POST /negocio/clientes/{id}/condiciones`, `GET .../condiciones/vigente` | negocio |
| Catálogo | `GET/POST /negocio/productos`, `GET/PATCH /negocio/productos/{id}`, `POST .../baja`, `.../reactivar`, `PUT/DELETE .../imagen` | negocio |
| Consulta del cliente | `GET /cliente/cuentas`, `GET /cliente/cuentas/{id}`, `GET /cliente/cuentas/{id}/condicion` | cliente |
| Imágenes | `GET /medios/productos/{archivo}` | público |

Reglas de la gestión (2B-2):

- **Contraseña temporal**: toda cuenta creada o restablecida por un administrador la recibe; hasta cambiarla (`POST /auth/cambiar-clave`) solo se permite `/auth/yo`.
- **Revocación permanente**: cambiar la contraseña, desactivar, **reactivar** o cambiar el negocio de una cuenta incrementa su versión de credenciales y anula todos sus tokens anteriores. Reactivar un negocio o restituir el acceso a una ficha **no** cierra las sesiones del titular en otros negocios: solo impide que un token anterior (reclamo `emi`, en microsegundos) vuelva a ver ese negocio o esa ficha.
- **Concurrencia**: los cambios de credenciales bloquean la fila del usuario (`SELECT … FOR UPDATE`) e incrementan la versión en SQL. Un inicio de sesión confirma, sobre la fila bloqueada, que la contraseña verificada sigue vigente: si se cambió o restableció mientras tanto, falla (401). El *rehash* solo se guarda en ese mismo caso. Las desactivaciones de administradores de plataforma se serializan con un bloqueo consultivo, para que nunca quede ninguno activo por dos operaciones cruzadas.
- **Cliente inactivo** (`estado_cliente`): no podrá comprar (fase 2B-3), pero conserva obligaciones e historial y sigue consultando su deuda. El acceso al portal se gestiona aparte, por ficha (`acceso_portal`).
- **Cuenta de cliente de otro negocio**: el negocio solo puede **invitarla** (`POST /negocio/clientes/{id}/portal` sin contraseña); el titular la acepta o la rechaza (`GET /cliente/invitaciones`, `POST /cliente/invitaciones/{id}/aceptar` o `/rechazar`). Una cuenta compartida solo la cambian su titular o la plataforma, y el intento de otro negocio se audita.
- **Condiciones de crédito**: se validan con el motor financiero, no se modifican (cada cambio es una versión nueva) y las ventas conservan la versión que usaron.
- **Catálogo**: código único por negocio y baja lógica. Las imágenes PNG/JPEG/WebP de hasta 2 MiB y 4096 px por lado se **decodifican y recodifican con Pillow**, lo que elimina metadatos y contenido añadido. Se guardan fuera del repositorio (`CREDITPYME_DIR_MEDIOS`) y son públicas solo mientras su negocio está activo. `python -m app.cli limpiar-medios [--simular]` elimina los archivos huérfanos con más de una hora de antigüedad; los más recientes pueden pertenecer a una subida en curso.
- **Auditoría**: cada alta, baja y modificación se confirma junto con la operación, incluido el cierre de la condición reemplazada. Se auditan como `ACCESO_DENEGADO` el perfil insuficiente, un recurso de otro negocio o cliente, las operaciones no permitidas sobre cuentas, la cuenta compartida y el uso de tokens revocados. Las consultas ordinarias no se auditan.
- **Moneda**: la regla provisional que bloqueaba cambiar la moneda con deuda se **retiró** (sería una regla financiera nueva); queda para la fase 2B-3.

Seguridad:

- **Contraseñas** con Argon2id (perfil RFC 9106: m = 64 MiB, t = 3, p = 4), con nuevo hash automático al iniciar sesión si cambian los parámetros. No hay autorregistro: el primer administrador de plataforma se crea por consola.
- **Tokens** firmados con HS256; se valida la firma, el algoritmo, el emisor, la audiencia y la expiración. El token solo identifica al usuario y su perfil.
- **Contexto** (negocio del administrador, cuentas del cliente) leído de la base de datos en **cada** petición, nunca de parámetros del navegador: desactivar una cuenta, un negocio o un cliente revoca al instante los tokens vigentes.
- **Errores** con un formato único `{"error": {"codigo", "mensaje", "detalles"}}`, sin trazas ni datos internos. Excepción: el rechazo de un *preflight* CORS lo responde el middleware de Starlette en texto plano.
- **Transacciones**: una sesión por petición con alcance `function`. El COMMIT termina **antes** de enviar la respuesta, así que si falla, no se entrega ningún token ni ningún 200.
- **Limitación de intentos**: 5 fallos por correo o 20 por IP en 15 minutos → `429 DEMASIADOS_INTENTOS` con `Retry-After`, sin ejecutar Argon2. El contador vive en la memoria de cada proceso; con varios procesos o réplicas debe complementarse con un limitador compartido (proxy).
- **Secreto JWT**: la plantilla lo deja vacío. Se rechazan los secretos cortos, los textos de ejemplo y los de poca variedad. Para generarlo: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

### Semántica y decisiones abiertas (auditoría de 2B-1)

| Tema | Comportamiento actual | Decisión pendiente |
|---|---|---|
| Revocación | **Resuelto en 2B-2** con la versión de credenciales (ver arriba) | — |
| Cuenta que administra dos negocios | **Resuelto en 2B-2**: la base admite un único negocio activo por administrador | — |
| Cliente dado de baja | **Resuelto en 2B-2**: sigue consultando; el portal se controla con `acceso_portal` | — |
| Alcance de la auditoría | **Resuelto en 2B-2**: operaciones que modifican el estado, accesos, rechazos de acceso y eventos de seguridad; no las consultas GET ni los 422 de validación | — |
| Entorno | OpenAPI visible en `desarrollo` y `pruebas`; si falta `CREDITPYME_ENTORNO`, se asume `desarrollo` | En despliegue, declarar siempre `CREDITPYME_ENTORNO=produccion` |

Responsabilidades previstas del backend (ver [`../docs/arquitectura/`](../docs/arquitectura/)):

- Autenticación con usuario y contraseña, y autorización por perfil.
- Gestión de negocios, usuarios, clientes, condiciones de crédito y catálogo.
- Cálculo financiero: conversión TEA/TN, cuota francesa con gracia capitalizada, pago en una sola fecha, interés moratorio y prelación de pagos. **(fase 1, implementado)**
- Tarea programada de corte del ciclo (opcional, `CREDITPYME_CORTES_INTERVALO_SEGUNDOS`). El estado VENCIDA se deriva al consultar, sin escribir en el cronograma. **(fase 3D, implementado)**
- Tarea programada de corte del ciclo y marcado de obligaciones vencidas.
- Registro de todas las operaciones en la tabla `auditoria`.

Tecnología aprobada: Python 3.11+ con FastAPI, PostgreSQL (Docker en local), SQLAlchemy y Alembic.

## Motor financiero (`app/finanzas/`)

Funciones puras sobre `Decimal`, sin base de datos ni API. Cada módulo corresponde a una fórmula (6.3) y a un algoritmo (7.x) del informe del Hito 1:

| Módulo | Regla del Hito 1 | Contenido |
|---|---|---|
| `periodos.py` | 7.1 | `DiasPeriodo`: año de 360 días y meses de 30 |
| `tasas.py` | 6.3.3–6.3.6, 7.2 | Nominal → efectiva, efectiva → efectiva, tasa para *d* días |
| `fechas.py` | 6.3.7, 7.8 | Convención 30/360, días inexistentes en el mes, ciclo de corte y fecha de pago |
| `gracia.py` | 6.3.7, 7.4 | Gracia total con capitalización única |
| `frances.py` | 6.3.8–6.3.11, 7.5, 7.6 | Cuota francesa vencida ordinaria y cronograma con ajuste único de la última cuota |
| `pago_unico.py` | 6.3.12, 7.7 | Pago en una sola fecha |
| `mora.py` | 6.3.13, 7.9 | Interés moratorio con tasa efectiva o nominal |
| `pagos.py` | 6.3.14, 7.10 | Total exigible, rechazo de pagos parciales, excedente e imputación mora → compensatorio → capital |
| `validaciones.py` | 6.3.2, 7.3, DDL | Límite de crédito, plazo máximo, condición de crédito |
| `operaciones.py` | 6.3.1, 7.11 | Venta al crédito completa (sin persistencia) |
| `redondeo.py` | 4.18, 6.3.15 | Importes a 2 decimales (medio hacia arriba); tasas a precisión completa; rechazo de `float` |

Criterios de precisión: los importes se redondean a dos decimales en los mismos puntos que el pseudocódigo (`Redondear2`); las tasas se mantienen con 34 dígitos significativos (cumple el mínimo de siete decimales) y solo se redondean para mostrarlas.

## Ejecutar las pruebas

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Windows
# .venv/bin/python -m pip install -r requirements-dev.txt     # Linux / macOS
.venv/Scripts/python -m pytest
```

Las pruebas de integración (`tests/integracion/`, marcador `integracion`) necesitan PostgreSQL (`docker compose up -d` y el archivo `.env`, ver [`../database/README.md`](../database/README.md)); si la base no responde se omiten. Usan la base `creditpyme_pruebas`, que vacían al empezar, y nunca la de desarrollo. Para ejecutar solo el motor: `pytest -m "not integracion"`. Para exigir la integración (fallar si no hay base de datos): `CREDITPYME_INTEGRACION_OBLIGATORIA=1`.

Las pruebas del motor (`tests/`) usan como valores esperados los casos verificados del Hito 1 (`tests/casos_hito1.py`): TEA-01 a TEA-05, TN-01 a TN-04, la tabla 30/360 y los casos límite de fechas FL-1 a FL-6. Comprueban los resultados finales, los pasos intermedios (días, tasas, capital tras la gracia) y cada fila de los cronogramas.

## Rendimiento (RNF-05)

`tests/integracion/test_rendimiento.py` mide las consultas habituales con 60 clientes y 240 ventas, en reposo y durante una generación de cortes, y exige menos de 2 s. Resultados en `docs/entrega/pruebas.md`. Para cumplirlo con margen, la pantalla Clientes usa `GET /negocio/clientes/credito` (crédito de todos los clientes en una consulta) y el listado de ventas carga cronogramas y detalle de forma anticipada.
