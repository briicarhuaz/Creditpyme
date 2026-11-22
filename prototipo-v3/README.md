# CreditPyme — prototipo web premium (versión final del Hito 1)

Prototipo navegable de CreditPyme con la identidad aprobada (logotipo **concepto 1 «Toldo ascendente»**) y el estilo **fintech premium oscuro**. Cubre los tres perfiles del enunciado.

> **Prototipo con datos simulados.** No tiene backend ni base de datos: los datos viven en `js/data.js` y los cambios se pierden al recargar.

## Cómo abrirlo

- **Doble clic** en `index.html` (inicio de sesión) o en `identidad.html` (logotipo y guía visual).
- **En línea:** https://briicarhuaz.github.io/Creditpyme/
- **Servidor local:** desde la raíz del repositorio, `python -m http.server 8731 --bind 127.0.0.1` y abrir `http://127.0.0.1:8731/prototipo-v3/`.
- **Escritorio, tablet y celular:** F12 → modo dispositivo (Ctrl+Shift+M) → 1440, 834 o 390 px.
- Tipografías Manrope e Inter desde Google Fonts; sin conexión se usan Segoe UI y equivalentes.

## Acceso

El perfil lo determina la cuenta con la que se inicia sesión. El bloque «Acceso de revisión por perfil» solo rellena el formulario con una cuenta de ejemplo (contraseña de revisión `revision2026`):

| Cuenta | Perfil | Abre |
|---|---|---|
| admin@santarosa.pe | Administrador del negocio | `negocio/panel.html` |
| rosa.quispe@correo.pe | Cliente | `cliente/portal.html` |
| soporte@creditpyme.pe | Administrador de plataforma | `plataforma/panel.html` |

## Pantallas por perfil

| Perfil | Pantallas |
|---|---|
| Todos | Inicio de sesión (`index.html`) |
| Administrador de plataforma | Resumen global, Negocios (alta, consulta, baja), Usuarios y accesos |
| Administrador del negocio | Inicio (panel), Clientes, Condiciones de crédito, Catálogo (tabla con miniaturas, detalle lateral, formulario), Nueva venta al crédito (aprobada / rechazada), Cronogramas, Registrar pago, Cuentas corrientes, Reportes (listado de pago del ciclo) |
| Cliente | Resumen, Mis cuotas, Pagos y estado de cuenta (sin acceso al catálogo ni a la operación del negocio) |

## Qué es simulado y qué no está implementado

| Acción | Comportamiento |
|---|---|
| Inicio de sesión | Validación de formato y comparación con 3 cuentas locales; sin servidor ni sesión real |
| Alta, edición y baja (catálogo) | Se aplican en la memoria de la página y se ven en la lista; se pierden al recargar |
| Guardar clientes, condiciones, negocios, usuarios, pagos y ventas | Muestran una confirmación; no persisten (sin base de datos) |
| Carga de imagen | Vista previa local; no se sube a ningún servidor |
| Descargas en PDF y recuperación de contraseña | Solo muestran un aviso |
| Cifras financieras | Valores verificados de los casos de prueba TEA-01..05 y TN-01..02 del informe; no se calculan en la página. Solo se suman importes (precio × cantidad), se agrupan por fecha o cliente y se compara el monto de la venta con el crédito disponible |

Nombres, documentos, RUC y correos son ficticios. Fecha de referencia: 16/10/2026.

## Imágenes del catálogo

Renders vectoriales originales con un mismo estudio (fondo verde carbón, luz principal desde arriba a la izquierda, sombra de contacto, brillos y textura de material), generados por `scripts/generar-productos.mjs`. **Son ilustraciones, no fotografías.** Pueden reemplazarse por fotografías propias en `assets/productos/` conservando el nombre de archivo.

## Estructura

```
prototipo-v3/
├── index.html · identidad.html
├── negocio/      9 pantallas del administrador del negocio
├── cliente/      3 pantallas del cliente
├── plataforma/   3 pantallas del administrador de plataforma
├── css/          tokens, app (componentes base), modulos, login, panel, catalogo
├── js/           data, ayudas, ui, render, marca (logotipo), layout (cabecera y menú por perfil)
├── assets/logo/  logotipo aprobado: horizontal oscuro y claro, símbolo y favicon
├── assets/logos/ registro de los tres conceptos propuestos
├── assets/productos/  imágenes del catálogo
└── scripts/      generar-logos.mjs, generar-productos.mjs
```

## Verificación

Ver `../tests/README.md`: comprobación de enlaces y recursos (`tests/verificar-enlaces.mjs`) y prueba de navegación en el navegador (`tests/navegacion.js`).
