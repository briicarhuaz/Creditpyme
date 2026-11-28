# Matriz de cumplimiento del Hito 2

Fuentes: *SI642 Enunciado del Trabajo Final 2026-20* (EN), informe del Hito 1 (H1: requisitos RF/RNF y diseño de interfaz) y rúbricas ABET/ICACIT del curso. Estado al 28/11/2026, rama `hito2-auditoria-continuacion`, después de corregir los 14 hallazgos de la auditoría independiente ([`docs/auditorias/2026-11-28/`](../auditorias/2026-11-28/INFORME_AUDITORIA_HITO2.md); correcciones en [`estado-actual.md`](estado-actual.md)). «Cumple» indica que los casos citados funcionaron; no certifica ausencia de defectos.

Leyenda: **Cumple** (implementado y probado) · **Evidencia** (implementado; falta presentarlo en el informe/video) · **Pendiente** · **Decisión** (contradicción o ambigüedad que decide el equipo).

## Requisitos funcionales del enunciado

| # | Requisito (fuente) | Estado | Implementación | Prueba / evidencia |
|---|---|---|---|---|
| 1 | Alta/baja de tiendas por el administrador del sistema, con credenciales y datos (EN 1) | Cumple | `plataforma/negocios.html`, `/plataforma/negocios` | `test_gestion_negocios_usuarios.py`, recorrido de navegador 3A/3B (captura 02) |
| 2 | Acceso de cliente y administrador de negocio con usuario y clave (EN 1, Hito 2) | Cumple | `/auth/login`, Argon2id, JWT, permisos por perfil | `test_api_autenticacion.py`, `test_api_autorizacion.py` |
| 3 | Alta/baja de productos y servicios con proveedor, marca, descripción, unidad, imagen, precio contado, precio crédito y modalidad (EN 2) | Cumple | `negocio/productos.html`, `/negocio/productos` | `test_gestion_catalogo_transacciones.py`, captura 03 |
| 4 | Alta/baja de clientes con tasa nominal o efectiva, moneda, límite, plazo máximo, fecha de corte y de pago (EN 3) | Cumple | `negocio/clientes.html`, `negocio/condiciones.html` (versiones inmutables) | `test_gestion_clientes_condiciones.py` |
| 5 | Método francés vencido ordinario, meses de 30 días, gracia total capitalizada (EN 4) | Cumple | `backend/app/finanzas/frances.py`, `gracia.py` | Casos TEA-01, TEA-03, TEA-05, TN-01, TN-02 (ver `pruebas.md`) |
| 6 | Pago al fin de ciclo con interés por los días de compra a pago y mora por días de atraso; compras posteriores al corte pasan al mes siguiente (EN 5) | Cumple | `pago_unico.py`, `mora.py`, `fechas.py` | Casos TEA-02, TN-03; navegador 3C (mora 10 días S/ 7.57) |
| 7 | No permitir compras que excedan el límite (EN 5) | Cumple | Validación en simulación y registro | Casos TEA-04, TN-04; navegador 3A/3B (rechazo por exceso) |
| 8 | No permitir pagos parciales (EN 5) | Cumple | Formulario y `PAGO_RECHAZADO` del servidor | `test_pagos.py`, navegador 3C |
| 9 | Generar en la fecha de corte el listado de pago con compras ordenadas, intereses y mora como ítem separado (EN 6) | Cumple (corregido, AUD-03) | `cortes.py` ordena por fecha y hora de compra; estado de cuenta con compra por ítem y tabla «Intereses por mora»; los estados emitidos antes de la corrección conservan su orden original | `test_cortes*.py`, `test_cortes_programados.py`, capturas 12 y 16 |
| 10 | Registrar todas las operaciones en la base de datos (Hito 2) | Cumple | Tabla `auditoria` (solo inserciones): LOGIN, LOGIN_FALLIDO, ALTA, BAJA, MODIFICACION, CAMBIO_CLAVE, VENTA, PAGO, rechazos, CORTE, ACCESO_DENEGADO | `test_gestion_auditoria_codex.py`, `test_pagos.py` |
| 11 | Convenciones del Anexo A: base 360, prelación mora → compensatorio → capital, 2 decimales en montos y ≥ 7 en tasas (EN Anexo A) | Cumple | Motor financiero; `NUMERIC(12,2)` y `NUMERIC(12,9)` (porcentaje con 9 decimales) | 209 pruebas del motor |
| 12 | Ayuda electrónica en cada campo (EN 6.b, H1 RNF-04) | Cumple | Botón «?» por campo, ayuda por pantalla y perfil (`guia.js`) | Navegador 3C (ayuda) |
| 13 | Aplicación web o móvil (Hito 2) | Cumple | Web adaptable: escritorio 1440×1000 y móvil 390×844 | Capturas 06, 07, 08, 14, 15 |
| 14 | Inventario e impuestos: no requeridos (EN) | No aplica | — | — |

## Requisitos no funcionales del Hito 1

| RNF | Requisito | Estado | Detalle |
|---|---|---|---|
| RNF-01 | Precisión financiera | Cumple | Casos del Hito 1 reproducidos al céntimo (`pruebas.md`) |
| RNF-02 | Acceso con login, contraseñas con hash, **HTTPS**, permisos por perfil | Cumple / **HTTPS al desplegar** | Login, Argon2id, permisos y aislamiento probados. HTTPS lo da Render (`*.onrender.com`); despliegue preparado en `render.yaml`, falta que el equipo cree las cuentas (`alojamiento.md`) |
| RNF-03 | Trazabilidad en AUDITORIA | Cumple | Ver fila 10 |
| RNF-04 | Ayuda por campo, errores junto al dato, diseño adaptable | Cumple | Ver filas 12 y 13 |
| RNF-05 | Consultas habituales < 2 s con la carga de un negocio pequeño | Cumple (medido) | `test_rendimiento.py` (60 clientes, 240 ventas): p95 ≤ 0,2 s en todas las consultas; ≤ 70 ms durante los cortes (ver `pruebas.md`) |
| RNF-06 | Integridad: FK, CHECK, transacciones | Cumple | Migraciones 0001–0005, `test_restricciones.py`, `test_consistencia_2b3.py` |
| RNF-07 | Respaldo diario y tarea programada de corte | Cumple (desarrollo local) | Tarea diaria del Programador de tareas con `respaldo.ps1` (verificación, retención de 14 días, registro y exclusión mutua); cortes automáticos cada 900 s en la API |

## Puntos contradictorios o ambiguos (ver `decisiones.md`)

| Tema | Fuente | Situación |
|---|---|---|
| Recuperación de contraseña por correo con enlace temporal | H1 §6.2 (pantalla de acceso) | **Resuelto:** se mantiene la clave temporal asignada por el administrador; la copia corregida del informe describe ese mecanismo |
| «Que el usuario se inscriba con un login y password» | EN Hito 2 | Las cuentas las crean los administradores (coherente con el H1). Ambigüedad de interpretación. |
| Costo o rendimiento efectivo del instrumento | Rúbrica ABET | TCEA = TEA porque no hay comisiones ni gastos; la diferencia de 0.0008 puntos se debe al redondeo (`tcea.md`) |
| Alojamiento y dirección web | EN entrega (PPT) | Preparado para Render Free + Neon Free (imágenes en PostgreSQL, raíz `/` → `/app/`); pasos en `alojamiento.md`. Falta crear las cuentas del equipo |

## Rúbricas

| Criterio | Evidencia en CreditPyme |
|---|---|
| ABET 1 / ICACIT A.c1: valor del dinero en el tiempo aplicado al flujo de una cuenta | Motor financiero, cronogramas, mora y cuenta corriente; casos del Hito 1 |
| ABET 1: instrumento financiero y costo efectivo | Crédito comercial en cuotas y pago único; argumento TCEA = TEA (`decisiones.md`) |
| ICACIT A.c2: al menos dos lenguajes, arquitectura de datos y de red | Python, JavaScript, SQL; PostgreSQL con migraciones y respaldos; API HTTP con CORS y despliegue planificado |
| ICACIT A.c3 / E: requisitos de negocio y técnicos, riesgos | Informe del Hito 1 + esta matriz + decisiones documentadas |
| ICACIT L: gestión del proyecto | Historial de Git por fases, plan de integración, registro de pruebas |
