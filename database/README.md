# Base de datos (PostgreSQL)

> **Estado:** diseño del Hito 1. Todavía no existe una base de datos en funcionamiento.

## `design/`

- [`creditpyme-ddl.sql`](design/creditpyme-ddl.sql): script DDL de referencia (PostgreSQL 15 o superior) con las 12 tablas: `usuario`, `negocio`, `cliente`, `condicion_credito`, `producto`, `auditoria`, `venta`, `detalle_venta`, `obligacion_pago`, `pago`, `movimiento_cuenta` y `estado_cuenta`.
- Modelo entidad-relación en dos partes: [`diag-er-1.png`](design/diag-er-1.png) (seguridad, negocio, clientes y catálogo) y [`diag-er-2.png`](design/diag-er-2.png) (ventas, obligaciones, pagos y estado de cuenta).

Para revisar el script en una base local de prueba:

```bash
createdb creditpyme_prueba
psql -d creditpyme_prueba -f database/design/creditpyme-ddl.sql
```

## `migrations/`

Reservada para el Hito 2: el DDL se convertirá en migraciones versionadas (`001_esquema_inicial.sql`, …) que el backend aplicará en orden.
