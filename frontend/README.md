# Aplicación web de CreditPyme — fases 3A, 3B, 3C y 3D

Aplicación multipágina HTML/CSS/JavaScript conectada a FastAPI y PostgreSQL. Reutiliza marca, ilustración de acceso, tokens, estilos, tablas, formularios, ayudas y navegación del prototipo aprobado. `prototipo-v3/` permanece como referencia del Hito 1. No requiere un framework nuevo ni compilación.

## Abrir la aplicación

Con PostgreSQL en la migración vigente (0006) y el entorno del backend configurados, ejecutar desde `backend/`:

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn app.main:crear_app --factory --host 127.0.0.1 --port 8000
```

Abrir **http://127.0.0.1:8000/app/**. Usar la cuenta existente; la integración no cambia credenciales ni crea usuarios de demostración en desarrollo. Si se necesita crear un administrador, se utiliza el CLI existente con una contraseña elegida por su titular y solicitada de forma interactiva.

FastAPI publica exclusivamente esta carpeta en `/app`, sin exponer la raíz del repositorio, `.env` ni el código del backend. También es posible servir la raíz en 8731 y abrir `/frontend/`. `js/config.js` usa el mismo origen bajo `/app/` y la API local en 8000 para el servidor estático separado. Otro despliegue requiere configurar la URL pública y sus orígenes CORS exactos. No abrir con `file://`.

## Funcionalidades conectadas

- Acceso real, expiración según `expira_en`, sesión por pestaña, cambio obligatorio de contraseña temporal y cambio de clave personal. Logout revoca todas las sesiones vigentes de la cuenta. No se guardan tokens ni contraseñas en `localStorage`.
- Plataforma: afiliación y modificación permitida de negocios, baja/reactivación y asignación de administrador; creación de usuarios PLATAFORMA/NEGOCIO, estado y restablecimiento de clave.
- Negocio: clientes, edición y estado, portal e invitaciones, acceso y restablecimiento sujetos a las restricciones existentes; condiciones con tasas efectivas/nominales, capitalización, moneda, límite, plazo, calendario e historial.
- Catálogo: productos y servicios, metadatos, precios, modalidades, edición, baja/reactivación e imágenes PNG/JPEG/WebP de hasta 2 MiB. La carga es binaria y el servidor valida y recodifica la imagen.
- Ventas: cliente y productos activos, cantidades, precio del catálogo, consulta del disponible, simulación sin persistencia, rechazo por crédito insuficiente, registro idempotente y cronograma real. La confirmación revalida precios, condiciones y saldo; la vista previa no es una reserva.
- Cliente: cuentas e invitaciones propias, condiciones vigentes y ventas/cronogramas con sus condiciones originales. No recibe datos de otras cuentas o negocios.

- Cobranza (3C, negocio): obligaciones por cliente con filtro por pagar/vencidas/pendientes/pagadas, mora y días de atraso liquidados por el servidor a la fecha local del negocio, registro de pagos **completos** (el formulario exige el total exigible y el servidor rechaza pagos parciales), medio de pago, vuelto, imputación mora → interés compensatorio → capital, historial de pagos, crédito utilizado y disponible actualizados.
- Cuenta corriente: cargos (venta, intereses, mora) y abonos (pagos) con el saldo registrado por el servidor en cada movimiento.
- Estados de cuenta: historial de cortes, detalle con la compra de cada ítem (fecha y venta), intereses por mora como ítem separado, totales del corte y botón «Generar cortes vencidos» (idempotente). Una consulta GET nunca genera cortes.
- Cliente (3C): portal con exigible, vencidas, próximo vencimiento y disponible por cuenta; obligaciones y pagos, cuenta corriente y estados de cuenta propios, sin acciones de cobro.
- Exportación: CSV (separador `;`, UTF-8 con BOM) de pagos, movimientos y estados de cuenta, e «Imprimir o guardar PDF» mediante el diálogo de impresión del navegador con estilos de impresión propios. No se genera un PDF en el servidor.
- Asistencia (3D): botón «?» de la cabecera con ayuda por perfil y pantalla, además de la ayuda por campo; aviso dos minutos antes de expirar la sesión; mensajes de carga, error y ausencia de datos.

Recuperación de contraseña: la realiza el administrador (negocio para sus clientes, plataforma para las demás cuentas) con una clave temporal de cambio obligatorio. No hay recuperación por correo: requeriría un servicio SMTP y credenciales que el proyecto no tiene. Tampoco hay refresh token.

Los precios se modifican en el catálogo, no desde la venta: el enunciado y el Hito 1 fijan el precio para crédito como fuente del monto. Las fórmulas permanecen en el motor existente; el navegador solo formatea importes y no calcula intereses, mora, saldos ni imputaciones. Cada campo dispone de ayuda y los errores se muestran sin borrar los datos del formulario.

## Organización

| Archivo | Responsabilidad |
|---|---|
| `js/config.js`, `js/api.js` | URL pública, HTTP, Bearer, sesión, errores y logout |
| `js/app.js` | Acceso, cambio de clave, guardas, menú por perfil, ayuda y aviso de expiración |
| `js/componentes.js` | Formularios, ayudas, tablas, diálogos, confirmaciones y errores |
| `js/administracion.js` | Paneles, negocios, usuarios, clientes, catálogo y condiciones |
| `js/ventas.js` | Simulación, venta idempotente, cronogramas y portal del cliente |
| `js/finanzas.js` | Obligaciones, pagos, mora, cuenta corriente, estados de cuenta y exportación CSV/impresión |
| `js/guia.js` | Ayuda funcional por perfil y pantalla |
| `css/`, `assets/`, `js/ui.js`, `js/marca.js` | Recursos visuales reutilizados y ajustes de integración |

`data-role` controla presentación; `/auth/yo` determina el perfil y la API autentica y autoriza cada petición. El negocio del administrador no se sustituye mediante parámetros del navegador.

## Verificación

`backend/tests/integracion/test_frontend_navegador.py` ejecuta Playwright con Uvicorn y PostgreSQL aislado. Comprueba los tres perfiles, cambios de clave, operaciones administrativas, clientes, historial, imagen y servicio desde móvil, rechazo por exceso, respuesta obsoleta de simulación, doble clic sin duplicados, recarga, persistencia con commits reales, aislamiento, expiración y revocación.

Se verifican escritorio 1440×1000 y móvil 390×844, sin errores JavaScript ni desbordamiento horizontal. Las capturas se conservan en `tests/evidencias/3a-3b/` al configurar `CREDITPYME_EVIDENCIAS`, excluidas de Git. Instrucciones reproducibles en `tests/README.md`.

`test_frontend_cobranza.py` ejecuta [`../tests/frontend-cobranza.cjs`](../tests/frontend-cobranza.cjs) con un reloj fijo del servidor y el caso TEA-02 del Hito 1: mora de 10 días (S/ 7.57), total exigible S/ 1 528.33, pago parcial bloqueado en el formulario y rechazado por el servidor, pago completo con vuelto S/ 1.67 y doble clic sin duplicados, cuenta corriente, CSV, cortes idempotentes, estado histórico (S/ 1 520.76), estado con intereses por mora como ítem (TEA-01, 25 días, S/ 6.49), aislamiento del cliente, móvil 390×844 y aviso de expiración. Capturas en `tests/evidencias/3c-3d/` con `CREDITPYME_EVIDENCIAS_3C`.
