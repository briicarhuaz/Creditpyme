# Plan de integración del frontend del Hito 2

El backend está validado con PostgreSQL 0005, autenticación por perfil, operaciones financieras y CORS para los dos orígenes locales del puerto 8731. La siguiente fase conectará la interfaz existente con la API, conservando HTML, CSS, navegación, componentes y ayudas. Este documento es un plan: no se han modificado `frontend/` ni `prototipo-v3/`.

## Elementos que se conservan

Las 17 páginas del prototipo incluyen acceso, identidad visual, nueve pantallas de negocio, tres de plataforma y tres de cliente. Se reutilizan sus estructuras, tablas, formularios, tarjetas, modales, iconos, logotipos, estilos adaptables y ayudas. `identidad.html` sigue siendo la referencia visual, no un módulo que necesite nuevos endpoints.

Se propone construir la aplicación funcional en la carpeta `frontend/` ya prevista en la arquitectura, partiendo de esos archivos cuando se autorice la integración. `prototipo-v3/` conserva la versión de referencia del Hito 1; no se crean otro repositorio ni un diseño paralelo. No se necesita incorporar React, Vue ni una compilación nueva.

`js/ui.js` y `js/ayudas.js` se aprovechan como componentes de presentación. `js/layout.js` conserva el menú y adapta su identidad a `/auth/yo`. `js/render.js` debe recibir respuestas de API mediante adaptadores, en vez de consultar el objeto global de demostración. Se reemplazan `window.CP_DATA`, fechas fijas, identificadores como `CLI-001`, cronogramas precalculados, cuentas de revisión, confirmaciones sin persistencia y resultados escritos directamente en HTML. No se mezclan datos ficticios con respuestas reales.

## Pantallas y endpoints existentes

Los prefijos de las rutas son absolutos respecto de la URL de la API, no de la carpeta de la página.

| Pantalla reutilizable | Endpoints disponibles | Ajuste mínimo de integración |
|---|---|---|
| `index.html` | `POST /auth/login`, `GET /auth/yo`, `POST /auth/cambiar-clave` | Login real, redirección por rol, expiración de sesión y flujo obligatorio de contraseña temporal. Retirar el acceso simulado de revisión de la aplicación funcional. |
| `plataforma/panel.html` | `GET /plataforma/negocios`, `GET /plataforma/usuarios` | Contar estados reales; no conservar cifras ficticias ni gráficas sin datos. |
| `plataforma/negocios.html` | `GET/POST /plataforma/negocios`, `GET/PATCH /plataforma/negocios/{id}`, acciones `/baja`, `/reactivar`, `PUT .../administrador` | Mapear el formulario al administrador nuevo o existente y mostrar los errores del servidor. |
| `plataforma/usuarios.html` | `GET/POST /plataforma/usuarios`, `GET .../{id}`, acciones `/desactivar`, `/reactivar`, `/restablecer-clave` | Solo se crean PLATAFORMA y NEGOCIO aquí. Las cuentas CLIENTE se gestionan desde su ficha; no enviar campos de negocio o nombre que el contrato no admite. |
| `negocio/panel.html` | `GET /negocio/actual`, `/clientes`, `/productos`, `/ventas`, `/clientes/{id}/obligaciones`, `/clientes/{id}/pagos` | Reutilizar tarjetas y tablas con cifras verificables. La deuda se toma de los totales del servidor y se separa por moneda. |
| `negocio/clientes.html` | `GET/POST /negocio/clientes`, `GET/PATCH .../{id}`, `/desactivar`, `/reactivar`, `/portal` y acciones de acceso | Persistir formularios, distinguir baja para comprar de acceso al portal y mostrar invitaciones a cuentas existentes. |
| `negocio/condiciones.html` | `GET/POST /negocio/clientes/{id}/condiciones`, `GET .../vigente` | Guardar una versión nueva; no editar la anterior. Mapear tasas, períodos, capitalización, moneda y calendario según OpenAPI. |
| `negocio/productos.html` | `GET/POST /negocio/productos`, `GET/PATCH .../{id}`, `/baja`, `/reactivar`, `PUT/DELETE .../imagen`, `GET /medios/productos/{archivo}` | Reutilizar catálogo y modales. Subir el archivo como cuerpo binario PNG/JPEG/WebP, no como JSON ni multipart. Usar la imagen devuelta por la API. |
| `negocio/venta.html` | `GET /negocio/clientes`, `/productos`, `/clientes/{id}/condiciones/vigente`, `/clientes/{id}/obligaciones`; `POST /negocio/ventas` | Crédito disponible del servidor, venta con `Idempotency-Key` y resultado financiero real. No enviar fecha, precio, tasa, intereses ni cuota calculados por el navegador. |
| `negocio/cronograma.html` | `GET /negocio/ventas`, `GET /negocio/ventas/{id}` | El detalle ya incluye el cronograma, intereses, amortización y saldos. Reemplazar casos TEA/TN fijos por selección de venta real. |
| `negocio/pagos.html` | `GET /negocio/clientes/{id}/obligaciones`, `/obligaciones/{id}`, `/clientes/{id}/pagos`; `POST /negocio/obligaciones/{id}/pagos` | Seleccionar el `id_obligacion` real, consultar el exigible actualizado y enviar monto/medio de pago. La fecha es del servidor: el campo editable del prototipo debe pasar a informativo. |
| `negocio/cuenta-corriente.html` | `GET /negocio/clientes/{id}/movimientos` | Mostrar la cadena real de cargos, abonos y saldos, sin reconstruir intereses en JavaScript. |
| `negocio/estado-cuenta.html` | `POST /negocio/cortes`, `GET /negocio/clientes/{id}/estados-cuenta`, `GET /negocio/estados-cuenta/{id}` | Seleccionar por `id_estado_cuenta`, corte, fecha de pago y moneda. No asumir un único estado por mes. Generar cortes mediante una acción explícita, no mediante una consulta GET. |
| `cliente/portal.html` | `GET /cliente/cuentas`, `/cuentas/{id}/condicion`, `/obligaciones`, `/pagos`, `/estados-cuenta` | Mostrar las cuentas propias por negocio y moneda; permitir elegir negocio. El cliente puede conservar deuda aunque esté inactivo para comprar. |
| `cliente/cuotas.html` | `GET /cliente/obligaciones?estado=...`, `GET /cliente/pagos` | Ya permite cuotas, vencimientos, mora y pagos. El cronograma completo y las tasas originales requieren el contrato adicional descrito abajo. |
| `cliente/estado-cuenta.html` | `GET /cliente/estados-cuenta`, `/estados-cuenta/{id}`, `/pagos`, `/movimientos` | Solo consultas propias, con filtro de negocio cuando corresponde; conservar la fotografía histórica y su moneda. |

## Contratos pendientes y decisiones de interfaz

1. **Simulación previa a confirmar la venta.** No existe un endpoint público de simulación. Si se mantiene la vista previa de cuota, gracia y ciclo, se necesita una ruta de lectura lógica, por ejemplo `POST /negocio/ventas/simulacion`, que reutilice el motor y las validaciones existentes sin insertar ventas. No se calcula en JavaScript ni se crea una venta para poder mostrar una vista previa. El registro definitivo vuelve a validar condiciones y crédito bajo bloqueo.
2. **Cronograma completo del cliente.** `/cliente/obligaciones` devuelve obligaciones e importes, pero no saldos inicial/final, modalidad completa ni tasas originales. `/negocio/ventas/{id}` ya contiene el cronograma, pero pertenece al administrador. Se necesita una consulta equivalente limitada a ventas de las fichas propias del cliente, sin abrir la ruta administrativa ni sustituir la tasa original por la condición vigente. Se reutilizan la venta persistida y su cronograma.
3. **Contraseña temporal.** El backend ya exige el cambio; falta un formulario o modal en la interfaz que permita únicamente `/auth/yo` y `/auth/cambiar-clave` mientras sea obligatorio. Tras el cambio se reemplaza el token por el devuelto por el servidor.
4. **Recuperación y sesión.** No hay recuperación pública por correo, refresh token ni endpoint de logout. El prototipo promete un enlace y una sesión persistente que hoy no existen. La primera integración debe ofrecer contacto con el administrador para restablecer la clave, sesión de pestaña con expiración y cierre local que elimine el token, sin prometer revocación en el servidor. Un envío por correo o una sesión persistente requerirían trabajo posterior explícito.
5. **Invitaciones entre negocios.** Ya existen `GET /cliente/invitaciones` y `POST /cliente/invitaciones/{id}/aceptar` o `/rechazar`. Falta incorporarlas al portal mediante un bloque o modal, sin rehacer su disposición general.
6. **PDF y paneles.** Los botones actuales de descarga solo muestran mensajes; no hay exportación PDF en la API. Debe implementarse una impresión/exportación comprobable o deshabilitar la promesa hasta esa fase. Los resúmenes iniciales pueden usar listados reales; un endpoint agregado de panel solo se justifica si evita muchas consultas. No se inventan series históricas para conservar una gráfica.

## Contrato común del cliente de API

- URL de API configurable, localmente `http://127.0.0.1:8000`; servir HTML por HTTP en 8731, no con `file://`. El frontend no contiene credenciales de PostgreSQL ni el secreto JWT.
- Peticiones autenticadas con Bearer. Se propone `sessionStorage` para conservar el token entre las páginas de una pestaña. El rol y las cuentas se recuperan mediante `/auth/yo`; `data-role` solo configura la presentación y nunca concede permisos.
- Gestionar carga, lista vacía, error de red y errores `{"error":{"codigo","mensaje","detalles"}}`. Un 401 vuelve al acceso, un 403 muestra la falta de permiso, un 409 conserva los datos del formulario y un 422 señala el campo. Evitar dobles envíos; no reintentar automáticamente un pago.
- Crear una clave de idempotencia por intento lógico de venta y conservarla al reintentar ese mismo cuerpo. Un cambio de cliente, productos o cantidades inicia otro intento. Los identificadores se toman de las respuestas; el número de cuota no sustituye al `id_obligacion` que proporciona la consulta de obligaciones.
- Importes y tasas se intercambian como cadenas decimales. La presentación no recalcula la cuota, mora, gracia ni crédito disponible. Se muestran las fechas en la zona del negocio, America/Lima por defecto; el navegador no decide la fecha efectiva de una operación.
- Adaptar etiquetas y enumeraciones (`UNICO`, `CUOTAS`, `AMBAS`, `ACTIVO`, `INACTIVO`) a textos legibles. Para usuarios sin nombre público, mostrar su correo real en vez de una identidad ficticia. Actualizar las ayudas que prometen recuperación por correo o fechas editables.

## Orden de integración propuesto

1. **Acceso y una consulta real.** Crear la base funcional desde los archivos existentes en `frontend/`, un cliente común de API y guardas de navegación. Conectar acceso, `/auth/yo`, cambio de clave, cierre local y `negocio/clientes.html` en modo consulta. Criterio de cierre: recargar conserva la sesión de pestaña, cada perfil recibe su menú real y un acceso indebido obtiene el rechazo del backend; no aparece `CP_DATA` como alternativa a un error.
2. **Administración y catálogo.** Negocios, usuarios, clientes, portal, condiciones e imágenes. Criterio: las altas/cambios sobreviven a recargar, los estados y validaciones coinciden con la API y las contraseñas temporales se gestionan correctamente.
3. **Ventas y cobranza.** Resolver primero la vista previa si se conserva; conectar venta, cronograma, obligaciones, pago y movimientos. Criterio: recorrido real de venta a pago con idempotencia, crédito y mora del servidor, sin duplicados ni pagos parciales.
4. **Estados y portal del cliente.** Incorporar el contrato de cronograma propio, las invitaciones y los cortes con calendarios en transición. Criterio: aislamiento entre negocios, consultas propias e inalterabilidad histórica comprobados desde el navegador.
5. **Cierre del Hito 2.** Revisar ayudas, impresión/exportación, accesibilidad, navegación adaptable y errores; ejecutar pruebas de navegador, preparar evidencias y completar despliegue HTTPS, conectividad y programación de cortes. No anunciar tareas automáticas como activas antes de instalarlas y verificarlas.

La primera tarea de la siguiente autorización debe limitarse al punto 1. No requiere nuevos endpoints financieros ni un rediseño. La prueba base de backend queda en 702 casos aprobados; las pruebas de interfaz se incorporarán conforme se conecten los flujos y usarán datos aislados.
