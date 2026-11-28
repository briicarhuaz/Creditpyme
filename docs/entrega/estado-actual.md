# Estado actual de CreditPyme (Hito 2)

**Fecha:** 28/11/2026 · **Rama:** `hito2-auditoria-continuacion` · **Esquema:** Alembic 0006 · **Sin despliegue ni merge a `main`.**

Este documento es la referencia vigente. Los README de cada carpeta y la matriz de cumplimiento conservan, además, el registro histórico de cada fase.

## Qué está implementado

Frontend HTML/CSS/JS modular servido por FastAPI en `/app/`, API REST con SQLAlchemy y PostgreSQL 16.

- **Acceso real por perfil.** La plataforma, el negocio o el cliente eligen su tipo de acceso. El formulario aparece vacío y el servidor valida la clave y el rol real; un perfil distinto se rechaza (`PERFIL_INCORRECTO`). No hay cuentas ni claves de demostración en la aplicación.
- **Plataforma.** Negocios (alta, edición, baja y reactivación, administrador), usuarios con su negocio asociado y filtros, alta de otros administradores de plataforma y resumen con clientes por negocio.
- **Negocio.** Panel con cartera, vencimientos por mes o cliente y cobros próximos; clientes y portal; condiciones versionadas; catálogo con imágenes y detalle; ventas al crédito con validación del límite; cronogramas; pagos completos con mora; cuenta corriente; cortes y estados de cuenta.
- **Cliente.** Resumen, ventas y cuotas, obligaciones, cuenta corriente y estados de cuenta de sus cuentas, sin acceso a información ajena.
- **Datos de demostración:** solo `database/scripts/sembrar_demo.py`, sobre la base separada `creditpyme_demo`. Se niega a ejecutarse en producción o contra un PostgreSQL remoto.

## Alta de administradores de plataforma

Un administrador de plataforma crea otro desde **Usuarios y accesos → Crear usuario → Perfil: Administrador de plataforma**, con una contraseña temporal. No se requiere SQL manual.

- **Primer acceso:** el nuevo administrador elige «Plataforma». Debe cambiar la clave temporal antes de usar la API (403 hasta entonces).
- **Permisos:** solo rutas de plataforma; las de negocio y cliente responden 403 y la interfaz lo redirige a su panel.
- **Desactivación:** otro administrador lo desactiva. Su sesión vigente deja de valer (401) y no puede volver a ingresar.
- **Protecciones existentes:** nadie se desactiva ni restablece su propia clave, y no se puede desactivar al último administrador activo.
- **Comprobación:** `test_ciclo_de_vida_de_un_administrador_de_plataforma_creado_desde_la_aplicacion` y el recorrido de navegador `frontend-e2e.cjs`.

## Auditoría independiente del 28/11/2026: hallazgos y correcciones

Informe original sin cambios: [`docs/auditorias/2026-11-28/INFORME_AUDITORIA_HITO2.md`](../auditorias/2026-11-28/INFORME_AUDITORIA_HITO2.md). Sus evidencias (capturas, logs y extractos de fuentes del curso) se conservan en local y no se publican.

Cada defecto se reprodujo con una prueba que falla con el código anterior y pasa con la corrección. En AUD-09 se verificó el código y luego se ejecutó la prueba solo contra un contenedor desechable.

| ID | Prioridad | Causa | Corrección | Verificación |
|---|---|---|---|---|
| AUD-01 | Alta | Cuenta corriente y CSV aplicaban la moneda actual de la cuenta a todos los movimientos | La API devuelve la moneda de la operación de cada movimiento (venta, o pago → obligación → venta → condición); la pantalla y el CSV la usan. Sin conversión ni reescritura | `test_moneda_historica_de_movimientos_y_moneda_vigente_de_la_linea` (negocio y cliente) |
| AUD-02 | Alta | El portal deducía la moneda de la primera venta (`'PEN'` sin ventas) | `moneda_cuenta` (condición vigente) en obligaciones y pagos; el portal usa esa moneda para la línea y la de cada venta para su deuda | Misma prueba: cuenta USD sin ventas y cambio a PEN |
| AUD-03 | Media | Los cortes ordenaban por vencimiento antes que por fecha de compra; el verificador exigía esa regla | Orden por fecha y hora de venta con desempate estable; verificador y dos pruebas ajustados a la regla del enunciado. Los estados ya emitidos conservan su orden | `test_listado_de_pago_ordena_las_compras_por_fecha` (caso 15/09 cuotas y 16/09 pago único) |
| AUD-04 | Media | El cronograma mostraba el estado guardado; obligaciones lo derivaba a la fecha | El cronograma deriva el estado de las cuotas impagas a la fecha local, con el mismo criterio y sin escribir | `test_cronograma_y_obligaciones_muestran_el_mismo_estado_sin_ejecutar_cortes` |
| AUD-05 | Media | La simulación no comprobaba el máximo de `NUMERIC(12,2)` de los resultados; el registro daba HTTP 500 | Validación común a simulación y registro de todos los importes persistidos, incluido el saldo de la cuenta (`MONTO_FUERA_DE_RANGO`, 409, mensaje claro); también en la mora del pago | `test_simulacion_aprobada_siempre_es_registrable` (caso límite del informe) |
| AUD-06 | Media | El tipo `Texto` validaba la longitud sin recortar espacios | Recorte y longitud mínima en todos los textos obligatorios; validación inmediata en el formulario | `test_nombre_de_cliente_solo_espacios_se_rechaza` (alta y edición) |
| AUD-07 | Baja | `modulos.css` se cargaba después de `panel.css` y dejaba 10 px para un icono de 34 px | Carril fijo de 34 px en las listas con icono (`.feed--iconos`) | Medición en navegador a 390 px: 0 px de superposición |
| AUD-08 | Baja | Pie y textos de ejemplo con `#64716c` (3,3–3,8:1) | Texto secundario legible con `--text-3` (5,6–6,4:1); el tono bajo queda para elementos decorativos y deshabilitados | Color computado del pie `rgb(138,151,146)` |
| AUD-09 | Alta | `test_respaldos` usaba el contenedor fijo `creditpyme-postgres` y restauraba sobre «creditpyme», que creaba en un contenedor aislado | Contenedor deducido del puerto de la conexión de pruebas (o `CREDITPYME_PRUEBAS_CONTENEDOR`), único y local, con verificación de una marca antes de actuar; `-Contenedor` explícito; destino de prueba existente | 5 pruebas de aislamiento; prueba real 6/6 en un contenedor desechable; contenedor original intacto |
| AUD-10 | Baja | No existía la consulta ampliada P05a | Detalle del producto (imagen, precios, atributos y estado) con botón «Detalle» o al seleccionar la fila | Recorrido de navegador y captura |
| AUD-11 | Baja | Los paneles omitían vencimientos por mes o cliente (P02) y clientes por negocio (P14) | `/negocio/resumen` con vencimientos agrupados; `/plataforma/resumen` con clientes por negocio; gráfico y barras del diseño aprobado | `test_paneles_con_vencimientos_por_mes_cliente_y_clientes_por_negocio` |
| AUD-12 | Media | El listado de usuarios no informaba el negocio | Negocios asociados (administra o cliente), perfiles legibles y filtros por perfil, estado y negocio | `test_usuarios_informan_su_negocio_asociado`; filtro en el recorrido de navegador |
| AUD-13 | Baja | README, matriz y decisiones describían fases y esquemas anteriores | Este documento; README raíz, backend y frontend, matriz y decisión del respaldo actualizados | Revisión de los archivos |
| AUD-14 | Baja | «Total exigible hoy» sumaba cuotas futuras | Totales `exigible_a_la_fecha` y `por_vencer`; indicadores «Exigible a la fecha», «Interés moratorio» y «Total pendiente del cronograma» | `test_exigible_a_la_fecha_separa_las_cuotas_futuras` y recorrido de cobranza |

## Resultados de pruebas (28/11/2026, este equipo)

| Conjunto | Aprobadas | Fallidas | Omitidas | No ejecutadas |
|---|---:|---:|---:|---:|
| Batería completa (PostgreSQL 16, integración obligatoria, Edge) | 763 | 0 | 0 | 1 (deseleccionada: respaldo real sobre el contenedor de desarrollo) |
| Respaldo real en contenedor desechable (`test_respaldos.py`) | 6 | 0 | 0 | 0 |
| Motor financiero (incluido en la batería) | 228 | 0 | 0 | 0 |
| Oráculo independiente de la auditoría (reejecutado sin sobrescribir la evidencia) | 466 | 0 | 0 | 0 |

Los conjuntos se solapan y no deben sumarse. Los 3 casos «de API» del oráculo comparan las respuestas guardadas durante la auditoría; las ventas actuales están cubiertas por la batería.

## Pendientes antes del despliegue

- Revisar el alojamiento: HTTPS, cabeceras (`frame-ancestors` / CSP), respaldos del PostgreSQL gestionado y configuración efectiva de la tarea de cortes. Nada de esto se probó todavía.
- Decidir si se conserva la ilustración del inicio de sesión del Hito 1, que muestra cifras decorativas fijas.
- No se probaron otros navegadores ni zonas horarias de extremo a extremo, volúmenes de miles de clientes ni los aspectos legales de privacidad.
- Autorización para fusionar con `main` y desplegar.
