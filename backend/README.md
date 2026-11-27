# Backend (Hito 2)

> **Estado:** implementadas con pruebas automatizadas la fase 1 (**motor financiero**), la fase 2A (**persistencia**: PostgreSQL 16 en Docker, modelos SQLAlchemy 2 en `app/db/` y migraciones Alembic en [`../database/migrations/`](../database/migrations/)) la fase 2B-1 (**API FastAPI**: conectividad, autenticación y autorización por perfil) y la fase 2B-2 (**gestión administrativa**: negocios, usuarios y credenciales, clientes y portal, condiciones de crédito con historial y catálogo con imágenes). Ventas, cronogramas, pagos, mora real y cortes se implementarán en la fase 2B-3. El diseño de la base de datos está explicado en [`../database/README.md`](../database/README.md).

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
- Registro de ventas y pagos, cuenta corriente y listado de pago del ciclo.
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
