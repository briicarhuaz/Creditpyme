# Backend (Hito 2)

> **Estado:** implementadas con pruebas automatizadas la fase 1 (**motor financiero**), la fase 2A (**persistencia**: PostgreSQL 16 en Docker, modelos SQLAlchemy 2 en `app/db/` y migraciones Alembic en [`../database/migrations/`](../database/migrations/)) y la fase 2B-1 (**API FastAPI**: conectividad, autenticación y autorización por perfil). Ventas, pagos, cronogramas, cortes y el CRUD de negocios, clientes y productos se implementarán en las fases siguientes. El diseño de la base de datos está explicado en [`../database/README.md`](../database/README.md).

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

| Método y ruta | Perfil | Qué hace |
|---|---|---|
| `GET /salud` | público | Consulta PostgreSQL y devuelve la versión del esquema; 503 si la base no responde |
| `POST /auth/login` | público | Correo y contraseña → token Bearer (JWT HS256, 30 min). Audita `LOGIN` / `LOGIN_FALLIDO` |
| `GET /auth/yo` | cualquiera autenticado | Usuario, perfil y contexto (negocio o cuentas de cliente) |
| `GET /plataforma/negocios` | administrador de plataforma | Negocios afiliados (solo lectura) |
| `GET /negocio/actual` | administrador de negocio | Su propio negocio |
| `GET /negocio/clientes`, `GET /negocio/clientes/{id}` | administrador de negocio | Clientes de su negocio (404 si el cliente es de otro) |
| `GET /cliente/cuentas`, `GET /cliente/cuentas/{id}` | cliente | Sus propias cuentas de crédito (404 si no son suyas) |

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
| Revocación | Cada petición vuelve a comprobar el usuario, su perfil y su negocio o sus cuentas: desactivar corta el acceso al instante. Pero **no es permanente**: si se reactiva la cuenta, un token anterior aún vigente (máx. 30 min) vuelve a servir. No hay lista de `jti` revocados | Si se exige invalidación permanente (p. ej. al cambiar la contraseña, que llegará en 2B-2): versión de credenciales en `usuario` o revocación por `jti` |
| Cuenta que administra dos negocios | Se deniega el acceso (`CONTEXTO_AMBIGUO`); el esquema lo permite | `UNIQUE (id_usuario_admin)` o selección explícita del negocio |
| Cliente dado de baja | Una ficha `INACTIVO` (o de un negocio inactivo) sale del contexto: el cliente deja de **consultar** esa cuenta, no solo de comprar | ¿Debe poder seguir consultando su deuda pendiente? |
| Alcance de la auditoría | Se auditan `LOGIN`, `LOGIN_FALLIDO` (con motivo) y las altas por consola. No se auditan las consultas, los 401/403 de las rutas protegidas ni los 422 de validación | Definir si «todas las operaciones» incluye las consultas y las denegaciones |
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
