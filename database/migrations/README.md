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
| 0003 | `versions/20261127_0003_ventas.py` | Clave de idempotencia y huella de solicitud de las ventas |
| 0004 | `versions/20261127_0004_estados_cuenta_inalterables.py` | Impide UPDATE, DELETE y TRUNCATE de estados y sus detalles |
| 0005 | `versions/20261127_0005_calendarios_cortes.py` | Moneda del estado y unicidad por cliente, corte, fecha de pago y moneda para conservar calendarios originales de ventas |
| 0006 | `versions/20261128_0006_medio_imagen.py` | Tabla `medio_imagen` (extensión): bytes de las imágenes del catálogo en producción sin disco persistente (`CREDITPYME_MEDIOS=bd`); nombre aleatorio validado y tamaño ≤ 2 MiB |

0005 no actualiza fotografías previas: su moneda queda en NULL y los triggers siguen activos. La bajada a 0004 falla si existen estados de distintos calendarios para un mismo cliente e instante; nunca borra estados para acomodarlos al esquema anterior. Los modelos de la aplicación requieren 0006 (0006 solo agrega una tabla; su bajada la elimina). La actualización de desarrollo se autoriza por separado; las pruebas de migración solo se ejecutan en `creditpyme_pruebas`.

Las correcciones respecto del DDL del Hito 1 están explicadas en [`../README.md`](../README.md).
