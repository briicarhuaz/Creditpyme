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
| Pagos, mora, cuenta corriente y cortes | Integración visual pendiente; las páginas solo informan esta situación, sin cifras ni operaciones simuladas. |

## Ajustes mínimos del backend

Simulación y registro comparten la preparación y las reglas existentes, incluido el motor financiero sin cambios. Una simulación válida no registra ventas, obligaciones, movimientos ni auditoría de operación. Los accesos indebidos mantienen su auditoría de seguridad. La vista previa no reserva precios ni crédito: la confirmación revalida bajo el bloqueo del cliente.

La respuesta de venta incorpora moneda y condición original. Las nuevas rutas del cliente comprueban titularidad y acceso a la ficha; no abren rutas administrativas. Logout reutiliza revocación y auditoría como MODIFICACION. No hay migraciones nuevas. CORS expone Retry-After y FastAPI sirve exclusivamente frontend/ bajo /app.

## Validación

Los contratos comprueban simulación sin escrituras y coincidencia con el registro, rechazo de exceso y precio manipulado, consultas propias, aislamiento, logout/revocación y publicación estática sin exposición del repositorio. Playwright verifica un recorrido completo con los tres perfiles, operaciones CRUD, historial, imagen, venta y cronograma, con commits reales comprobados desde otra conexión SQL.

Se prueban respuesta de simulación obsoleta, doble clic, expiración, permisos, escritorio 1440×1000 y móvil 390×844, incluidos menú, tablas y formulario de servicio. Capturas y resultado local en tests/evidencias/3a-3b/, excluidos de Git. Las pruebas usan datos ficticios de creditpyme_pruebas, sin cuentas de demostración ni cambios en desarrollo.

## Siguiente bloque pendiente de autorización

1. Integrar visualmente obligaciones, pagos y mora, con exigible actualizado y fecha real del servidor, sin pagos parciales ni reintentos automáticos de cobro.
2. Integrar movimientos y estados históricos, seleccionados por identificador, corte, fecha de pago y moneda; respetar calendarios en transición. Una consulta GET no genera cortes.
3. Completar impresión/exportación verificable, ayudas del bloque nuevo, evidencias finales, despliegue HTTPS y programación de cortes. No anunciar PDF, recuperación por correo ni tareas automáticas antes de implementarlos y validarlos.

Estas tareas no forman parte de las fases 3A y 3B entregadas. Detalles de uso y archivos en frontend/README.md.
