# Aplicación web de CreditPyme — fases 3A y 3B

Aplicación multipágina HTML/CSS/JavaScript conectada a FastAPI y PostgreSQL. Reutiliza marca, ilustración de acceso, tokens, estilos, tablas, formularios, ayudas y navegación del prototipo aprobado. `prototipo-v3/` permanece como referencia del Hito 1. No requiere un framework nuevo ni compilación.

## Abrir la aplicación

Con PostgreSQL 0005 y el entorno del backend configurados, ejecutar desde `backend/`:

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

Pagos, mora, cuenta corriente y estados de cuenta muestran únicamente un aviso de módulo pendiente, sin datos simulados ni operaciones ficticias. Recuperación por correo, refresh token y exportación PDF tampoco se anuncian como disponibles. El restablecimiento actual lo realiza el administrador.

Los precios se modifican en el catálogo, no desde la venta: el enunciado y el Hito 1 fijan el precio para crédito como fuente del monto. Las fórmulas permanecen en el motor existente; el navegador solo formatea importes. Cada campo dispone de ayuda y los errores se muestran sin borrar los datos del formulario.

## Organización

| Archivo | Responsabilidad |
|---|---|
| `js/config.js`, `js/api.js` | URL pública, HTTP, Bearer, sesión, errores y logout |
| `js/app.js` | Acceso, cambio de clave, guardas, menú por perfil y módulos pendientes |
| `js/componentes.js` | Formularios, ayudas, tablas, diálogos, confirmaciones y errores |
| `js/administracion.js` | Paneles, negocios, usuarios, clientes, catálogo y condiciones |
| `js/ventas.js` | Simulación, venta idempotente, cronogramas y portal del cliente |
| `css/`, `assets/`, `js/ui.js`, `js/marca.js` | Recursos visuales reutilizados y ajustes de integración |

`data-role` controla presentación; `/auth/yo` determina el perfil y la API autentica y autoriza cada petición. El negocio del administrador no se sustituye mediante parámetros del navegador.

## Verificación

`backend/tests/integracion/test_frontend_navegador.py` ejecuta Playwright con Uvicorn y PostgreSQL aislado. Comprueba los tres perfiles, cambios de clave, operaciones administrativas, clientes, historial, imagen y servicio desde móvil, rechazo por exceso, respuesta obsoleta de simulación, doble clic sin duplicados, recarga, persistencia con commits reales, aislamiento, expiración y revocación.

Se verifican escritorio 1440×1000 y móvil 390×844, sin errores JavaScript ni desbordamiento horizontal. Las capturas se conservan en `tests/evidencias/3a-3b/` al configurar `CREDITPYME_EVIDENCIAS`, excluidas de Git. Instrucciones reproducibles en `tests/README.md`.
