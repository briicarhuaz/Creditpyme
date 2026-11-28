# Integración del frontend del Hito 2

## Fases 3A y 3B implementadas

La aplicación está en `frontend/` y se abre en `/app/` del backend. Conserva la referencia del Hito 1 en `prototipo-v3/`, sin modificarla. No utiliza un framework nuevo. Se sustituyeron acceso ficticio, CP_DATA, fechas fijas, cronogramas precalculados y confirmaciones sin persistencia en los módulos conectados.

| Módulo | Integración |
|---|---|
| Acceso y contraseña | Login, /auth/yo, cambio temporal/personal, expiración y nuevo /auth/logout con revocación de sesiones mediante la versión de credenciales existente. |
| Plataforma | Panel con conteos reales, negocios, administradores y usuarios con sus operaciones autorizadas. |
| Clientes | Registro, consulta, edición permitida, estado para comprar, portal/invitaciones y gestión del acceso. |
| Condiciones | Versiones con tasas efectivas/nominales, capitalización, límite, moneda, plazo y calendario; historial inmutable. |
| Catálogo | Productos/servicios, metadatos, precios, modalidades, baja/reactivación e imagen binaria. |
| Ventas | Nuevo POST /negocio/ventas/simulacion y registro existente con Idempotency-Key. |
| Cronogramas | Venta persistida, obligaciones, moneda y condición original, también mediante GET /cliente/ventas y /cliente/ventas/{id} con titularidad comprobada. |
| Pagos, mora, cuenta corriente y cortes | Integrados en la fase 3C (ver abajo). |

## Ajustes mínimos del backend

Simulación y registro comparten la preparación y las reglas existentes, incluido el motor financiero sin cambios. Una simulación válida no registra ventas, obligaciones, movimientos ni auditoría de operación. Los accesos indebidos mantienen su auditoría de seguridad. La vista previa no reserva precios ni crédito: la confirmación revalida bajo el bloqueo del cliente.

La respuesta de venta incorpora moneda y condición original. Las nuevas rutas del cliente comprueban titularidad y acceso a la ficha; no abren rutas administrativas. Logout reutiliza revocación y auditoría como MODIFICACION. No hay migraciones nuevas. CORS expone Retry-After y FastAPI sirve exclusivamente frontend/ bajo /app.

## Validación

Los contratos comprueban simulación sin escrituras y coincidencia con el registro, rechazo de exceso y precio manipulado, consultas propias, aislamiento, logout/revocación y publicación estática sin exposición del repositorio. Playwright verifica un recorrido completo con los tres perfiles, operaciones CRUD, historial, imagen, venta y cronograma, con commits reales comprobados desde otra conexión SQL.

Se prueban respuesta de simulación obsoleta, doble clic, expiración, permisos, escritorio 1440×1000 y móvil 390×844, incluidos menú, tablas y formulario de servicio. Capturas y resultado local en tests/evidencias/3a-3b/, excluidos de Git. Las pruebas usan datos ficticios de creditpyme_pruebas, sin cuentas de demostración ni cambios en desarrollo.

## Fases 3C y 3D implementadas (Claude Code, 27/11/2026)

| Módulo | Integración |
|---|---|
| Obligaciones y pagos (negocio) | `GET /negocio/clientes/{id}/obligaciones` con filtro de estado, liquidación fresca con `GET /negocio/obligaciones/{id}` antes de pagar, `POST /negocio/obligaciones/{id}/pagos` y `GET /negocio/clientes/{id}/pagos`. Solo pagos completos; vuelto, medio e imputación del servidor. |
| Cuenta corriente | `GET /negocio/clientes/{id}/movimientos` y `GET /cliente/movimientos`; saldo de cada movimiento. |
| Estados de cuenta | `POST /negocio/cortes`, historial y detalle (negocio y cliente). El detalle incluye `id_venta` y `fecha_compra` de cada ítem; la mora se presenta como ítem separado. |
| Portal del cliente | Exigible, vencidas, próximo vencimiento y disponible por cuenta; obligaciones, pagos, movimientos y estados propios. |
| 3D | Ayuda por perfil y pantalla, aviso previo a la expiración de la sesión, CSV e impresión/PDF del navegador, estados de carga/error/vacío, móvil. |

Ajustes del backend: relación de solo lectura `EstadoCuentaDetalle.obligacion` (sin cambios de esquema ni migraciones) y tarea periódica opcional de cortes (`CREDITPYME_CORTES_INTERVALO_SEGUNDOS`, 0 = desactivada), que llama a la misma generación idempotente que la API y el CLI. El motor financiero no se modificó.

## Pendiente

1. Activar la tarea de cortes en el `.env` del entorno que se despliegue (decisión del responsable) o programar el CLI `python -m app.cli corte` en el sistema operativo.
2. Despliegue HTTPS con su origen CORS exacto.
3. Recuperación de contraseña por correo: requiere SMTP y credenciales; hoy la realiza el administrador.
