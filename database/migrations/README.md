# Migraciones (Alembic)

Las migraciones son la fuente de verdad del esquema. Se ejecutan desde `backend/`, que contiene `alembic.ini`:

```bash
cd backend
.venv/Scripts/python -m alembic upgrade head      # aplica todas las migraciones
.venv/Scripts/python -m alembic downgrade base    # las revierte todas
.venv/Scripts/python -m alembic check             # falla si los modelos y las migraciones difieren
.venv/Scripts/python -m alembic revision --autogenerate -m "descripción"   # nueva migración (revisarla a mano)
```

La URL de conexión se toma de las variables de entorno (archivo `.env` de la raíz); nunca se escribe en `alembic.ini`.

| Revisión | Archivo | Contenido |
|---|---|---|
| 0001 | `versions/20261126_0001_esquema_inicial.py` | 12 tablas del Hito 1 corregidas, tabla `estado_cuenta_detalle` y auditoría inalterable |
| 0002 | `versions/20261126_0002_gestion_administrativa.py` | Un negocio activo por administrador, versión de credenciales y contraseña temporal, acceso al portal por ficha, vigencia e inmutabilidad de las condiciones de crédito, descripción completa del producto y nuevas acciones de auditoría |

Las correcciones respecto del DDL del Hito 1 están explicadas en [`../README.md`](../README.md).
