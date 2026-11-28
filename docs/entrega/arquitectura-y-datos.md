# Arquitectura, conectividad, base de datos y código fuente

## 1. Arquitectura

```
Navegador (HTML, CSS, JavaScript ES modules; escritorio y móvil)
   │  HTTPS en despliegue / HTTP local · JSON · token Bearer (JWT) · sin cookies
   ▼
FastAPI + Uvicorn (Python 3.13)
   ├─ /app/        frontend estático (solo la carpeta frontend/)
   ├─ /auth        login, sesión, cambio de clave, logout con revocación
   ├─ /plataforma  negocios y usuarios
   ├─ /negocio     clientes, condiciones, catálogo, ventas, pagos, cortes, estados
   ├─ /cliente     consulta de cuentas, ventas, obligaciones, pagos, estados
   ├─ servicios/   reglas de negocio, cerrojos, auditoría
   ├─ finanzas/    motor financiero puro (Decimal): tasas, gracia, francés, pago único, mora, prelación
   └─ tarea opcional de cortes (CREDITPYME_CORTES_INTERVALO_SEGUNDOS)
   │  SQLAlchemy 2 + psycopg 3 (transacciones, SELECT … FOR UPDATE)
   ▼
PostgreSQL 16 (Docker; puerto solo en 127.0.0.1) · migraciones Alembic 0001–0005 · respaldos pg_dump
```

Diagramas: [`../arquitectura/diag-arquitectura.png`](../arquitectura/diag-arquitectura.png), flujo de algoritmos [`../arquitectura/diag-flujo-algoritmos.png`](../arquitectura/diag-flujo-algoritmos.png), modelo entidad-relación [`../../database/design/`](../../database/design/).

## 2. Conectividad (evidencias)

| Comprobación | Resultado (28/11/2026) |
|---|---|
| `GET /salud` | `{"estado":"ok","base_datos":"ok","version_esquema":"0006"}` |
| Motor de base de datos | PostgreSQL 16.14, base `creditpyme`, esquema Alembic 0005 |
| API publicada | 67 operaciones: salud 1, auth 4, plataforma 13, negocio 35, cliente 13, medios 1 (OpenAPI en `/docs` fuera de producción) |
| Frontend | 44 recursos HTML/CSS/JS/SVG bajo `/app/` con HTTP 200; `.env` y código del backend no accesibles (404) |
| Seguridad del transporte | Petición sin token → 401; perfil incorrecto → 403; recurso de otro negocio o cliente → 404 auditado |
| CORS | Orígenes explícitos, sin comodines ni credenciales; expone `Retry-After` |
| Navegador real | Edge (Playwright): tres perfiles, escritorio y móvil, 0 errores JavaScript |

## 3. Base de datos

- **13 tablas de negocio + `alembic_version`:** usuario, negocio, cliente, condicion_credito (versionada; una ACTIVA por cliente), producto, venta, detalle_venta, obligacion_pago, pago, movimiento_cuenta, estado_cuenta, estado_cuenta_detalle, auditoria (solo inserciones, protegida por disparador).
- **Tipos:** importes `NUMERIC(12,2)`, tasas `NUMERIC(12,9)` en porcentaje, instantes `timestamptz` en UTC (zona horaria del negocio: America/Lima).
- **Integridad:** claves foráneas compuestas por negocio (aislamiento), CHECK de dominios y montos, UNIQUE de idempotencia de ventas, de un pago por obligación y de un estado por cliente, corte, fecha de pago y moneda.
- **Migraciones** (`database/migrations/versions/`):

  | Versión | Contenido |
  |---|---|
  | 0001 | Esquema inicial completo (tablas, claves, restricciones y auditoría de solo inserción) — fase 2A |
  | 0002 | Gestión administrativa (fase 2B-2): clave temporal, portal e invitaciones, versiones inmutables de condición |
  | 0003 | Idempotencia de las ventas al crédito |
  | 0004 | Estados de cuenta y detalles inalterables — fase 2B-3 |
  | 0005 | Estados por calendario original, sin reescribir fotografías anteriores (UNIQUE con moneda) |

- **Bases:** `creditpyme` (desarrollo) y `creditpyme_pruebas` (pruebas automatizadas, que la vacían al iniciar). Script DDL de referencia: `database/design/creditpyme-ddl.sql`.

## 4. Respaldos y restauración

| Script | Función |
|---|---|
| `database/scripts/respaldo.ps1` | `pg_dump -Fc` dentro del contenedor (credenciales no salen del contenedor), copia a `respaldos/` (fuera de Git), SHA-256, **verificación restaurando en una base temporal y comparando filas de todas las tablas** (15 con `alembic_version` desde la migración 0006), retención (14 días por defecto; solo borra `creditpyme_*.dump` antiguos). Salida JSON. |
| `database/scripts/restaurar.ps1` | Comprueba el SHA-256 y restaura **solo en una base nueva**; se niega a sobrescribir una base existente. |

Evidencia: respaldo real de `creditpyme` del 28/11/2026, 80 KB, verificado (14 tablas iguales) en 1 s. Prueba automatizada `test_respaldos.py`.

```powershell
powershell -ExecutionPolicy Bypass -File database\scripts\respaldo.ps1                    # base del .env
powershell -ExecutionPolicy Bypass -File database\scripts\restaurar.ps1 -Archivo respaldos\<archivo>.dump -BaseDestino creditpyme_restaurada
```

## 5. Código fuente y tecnologías

| Capa | Tecnología | Ubicación | Tamaño aprox. |
|---|---|---|---|
| Motor financiero | Python 3.13, `decimal` | `backend/app/finanzas/` | 13 módulos |
| API y servicios | FastAPI 0.165, Uvicorn 0.54, SQLAlchemy 2.1, Alembic 1.20, psycopg 3.3, Argon2id, PyJWT, Pillow | `backend/app/` | ≈ 6 100 líneas |
| Frontend | HTML5, CSS, JavaScript (ES modules), sin framework ni compilación | `frontend/` | 19 páginas, ≈ 2 000 líneas JS/CSS |
| Base de datos | PostgreSQL 16 (Docker Compose) | `database/`, `docker-compose.yml` | 5 migraciones |
| Pruebas | pytest 9, httpx, Playwright (Node 24, Edge) | `backend/tests/`, `tests/` | 725 pruebas |
| Prototipo del Hito 1 | HTML/CSS/JS | `prototipo-v3/` | referencia, sin cambios |

Lenguajes empleados: **Python, JavaScript y SQL** (rúbrica ICACIT A.c2: al menos dos).

## 6. Requisitos de hardware y software (para el PPT)

| Elemento | Mínimo recomendado |
|---|---|
| Servidor (API + PostgreSQL) | 1 vCPU, 1 GB RAM, 5 GB de disco; Docker o PostgreSQL 16; Python 3.11+ |
| Cliente | Navegador actual (Chrome, Edge, Firefox, Safari) en computadora, tablet o celular; sin instalación |
| Red | HTTPS en producción; el puerto de PostgreSQL no se expone a Internet |
