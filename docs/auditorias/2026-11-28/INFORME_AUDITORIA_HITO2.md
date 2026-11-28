# Auditoría independiente de CreditPyme — Hito 2

**Fecha:** 28 de noviembre de 2026 · **Zona de referencia:** America/Lima.  
**Rama:** `hito2-auditoria-continuacion`.  
**Commit auditado:** `8e9363a00255550d1ea98f9bb71c087a92f17655`.  
**Modalidad:** auditoría; no se corrigió código, no se modificó el informe académico y no se hicieron commits, merges ni despliegues.

## A. Resumen ejecutivo

CreditPyme ya completa recorridos reales de los tres perfiles: la plataforma afilia negocios, cada negocio registra clientes, condiciones, productos, ventas y pagos, y los clientes consultan sus operaciones desde otra sesión. Los registros se confirman en PostgreSQL. El motor financiero coincide con el recálculo independiente en los casos ejecutados.

**No recomiendo aprobar todavía el despliegue para uso real.** Hay errores confirmados en la moneda mostrada al cliente, la moneda del historial y su CSV, el orden del listado de pago, la actualización del estado de cuotas y la correspondencia entre simulación y persistencia para importes límite. No se demostró un acceso administrativo no autorizado ni una lectura cruzada entre negocios en las pruebas ejecutadas.

Se documentan **14 hallazgos: 0 críticos, 3 altos, 5 medios y 6 bajos**. Dos altos afectan la información financiera presentada; el tercero afecta el aislamiento de la infraestructura de pruebas. Los hallazgos bajos incluyen diferencias del diseño del Hito 1, una etiqueta financiera confusa y documentación desactualizada, que deben distinguirse de obligaciones financieras del enunciado.

### Resultados verificables

| Bloque | Resultado | Evidencia |
|---|---|---|
| Batería existente, integración obligatoria | 749 casos ejecutados: primera pasada 745 aprobados y 4 fallidos; tres fallos de ubicación temporal se repitieron y aprobaron. Resultado consolidado: **748 casos únicos aprobados y 1 prueba de infraestructura no aprobada** | `evidencias/suite.xml`, `suite.log`, `repeticion-imagenes.log` |
| Recálculo financiero independiente | **466 aprobados, 0 fallidos**; oráculo Decimal a 60 dígitos | `evidencias/finanzas-independiente.json` |
| Casos adicionales de navegador/API y contraste de sus capturas | **75 entradas: 63 aprobadas, 11 fallidas, 1 bloqueada**. Varias entradas agrupan microacciones; los once fallos corresponden a nueve defectos funcionales, visuales o de texto distintos | `evidencias/casos-independientes.json` |
| Pantallas de los tres perfiles | 17 pantallas × 3 tamaños = **51 capturas**: 1440×1000, 768×1024 y 390×844 | `evidencias/pantallas-responsive.json` y carpetas por perfil |
| Recorridos de navegador de la batería | Ambos aprobados; tres perfiles, commits reales, pago, CSV, cortes, impresión y móvil | `evidencias/suite-3ab/resultado.json`, `suite-3cd/resultado.json` |
| Persistencia del recorrido adicional | 2 negocios, 87 clientes, 3 productos/servicios, 7 ventas, 13 obligaciones, 2 pagos y 4 estados de cuenta; 183 registros de auditoría en la fotografía final | `evidencias/postgresql-verificacion.json` |
| Respaldo dirigido al contenedor nuevo | Restauración verificada: **15 tablas con iguales cantidades de filas** | `evidencias/respaldo-aislado.log` |

Estos bloques se solapan en funcionalidades. No deben sumarse para anunciar una cantidad global de pruebas independientes ni un porcentaje global de cumplimiento.

### Contexto reconstruido después de los cambios desde otra PC

Se partió de los archivos actuales. El repositorio estaba limpio y en la rama solicitada. Una consulta de solo lectura a GitHub confirmó que la cabeza remota de esa rama también era `8e9363a`. Los commits recientes incluyen el acceso real por perfil y el retiro de accesos de demostración. No se usó como referencia operativa una versión anterior de la conversación.

La aplicación vigente tiene frontend HTML/CSS/JavaScript modular, FastAPI, SQLAlchemy, PostgreSQL y Alembic **0006**. Los README conservan referencias antiguas a fases 3A/3B y esquema 0005, aunque pagos, mora, estados y almacenamiento de imágenes en PostgreSQL ya existen.

### Entorno seguro y sus límites

- Se creó exclusivamente para este trabajo `creditpyme-auditoria-20261128`, PostgreSQL 16, enlazado a `127.0.0.1:55439`. Los contenedores existentes no se reiniciaron ni reconfiguraron.
- La batería usó `creditpyme_pruebas` **del contenedor nuevo**. El recorrido adicional usó otra base nueva, `creditpyme_auditoria_pruebas`, inicialmente sin negocios ni clientes.
- La aplicación auditada se sirvió en `http://127.0.0.1:8017/app/`. El prototipo se sirvió por separado en 8019. No se asumió vigente la antigua dirección 8001.
- Se emplearon cuentas desechables, datos ficticios y claves generadas o exclusivas de pruebas. Las evidencias no contienen tokens ni contraseñas.
- El reloj de negocio se controló desde el arnés de auditoría, sin cambiar el reloj de Windows ni el código de la aplicación. JWT, fechas de creación y algunos metadatos conservan la hora real. Las fechas financieras de septiembre a noviembre son escenarios de prueba deliberados.
- **Excepción detectada en la batería:** `test_respaldos.py` ignora la conexión configurada y llama al contenedor fijo `creditpyme-postgres`. Intentó leer su base local `creditpyme_pruebas` para un volcado; falló antes de verificar/restaurar. No vació esa base. Los temporales de esa ejecución se retiraron del entregable. Véase AUD-09. El respaldo se comprobó después indicando explícitamente el contenedor nuevo.
- No se migraron, vaciaron ni restauraron bases existentes. La limpieza se limitó a temporales creados por esta auditoría.

## B. Fuentes y matriz de cobertura

### Fuentes y precedencia

1. `C:\Users\User\Documents\Finanza\SI642_Enunciado del Trabajo Final 2026-20.pdf`, especialmente páginas 2–3, 5, 7 y Anexo A, página 8. Texto de consulta: `evidencias/enunciado-oficial.txt`.
2. `C:\Users\User\Documents\Finanza\Trabajo Final\CreditPyme_Hito1.docx`: requisitos RF/RNF, pantallas 6.2, fórmulas 6.3, casos 6.4 y algoritmos 7.1–7.12.
3. Documentación vigente del repositorio: `docs/requisitos/`, `docs/hito-1/`, `docs/entrega/decisiones.md`, `matriz-cumplimiento.md` y documentación de backend/frontend.
4. `prototipo-v3/`, como referencia de diseño y navegación; no como prueba de persistencia o cálculo.
5. Código y pruebas del commit auditado, más resultados efectivamente obtenidos durante esta sesión.

Las extracciones completas de los Word se mantuvieron en temporales fuera del entregable para no copiar datos académicos personales al repositorio. No se alteró ningún documento original.

**Criterio:** CUMPLE significa que los casos citados funcionaron dentro del alcance indicado; no afirma ausencia universal de defectos. CUMPLE PARCIALMENTE identifica una operación existente con fallos o una parte del diseño ausente. NO PROBADO conserva una limitación real. NO APLICA distingue exclusiones y funcionalidades de demostración.

### Enunciado oficial

| Fuente | Exigencia | Estado | Prueba y limitación |
|---|---|---|---|
| §1 | Alta/baja de negocios y accesos por perfil | CUMPLE | Dos sectores creados por UI; edición en batería; baja/reactivación, reasignación y revocación adicionales |
| §2 | Catálogo completo, imágenes, precios y modalidades | CUMPLE PARCIALMENTE | Alta, edición, imágenes y bajas funcionan; falta P05a del diseño, AUD-10 |
| §3 | Clientes y condiciones individuales nominales/efectivas, moneda, línea, plazo y calendario | CUMPLE PARCIALMENTE | Versionado y tasas funcionan; nombre vacío semánticamente aceptado y moneda mal presentada, AUD-02/AUD-06 |
| §4 | Francés ordinario y gracia total; ejemplo septiembre–diciembre | CUMPLE | Recálculo y venta real: gracia 11 días, vencimientos 26/10, 26/11, 26/12 |
| §5 | Pago único, corte exacto, mora, crédito y rechazo de parciales | CUMPLE | Casos propios y batería; excedente tratado como vuelto, sin aumentar el abono financiero |
| §6 | Listado al corte, compras cronológicas e intereses separados | CUMPLE PARCIALMENTE | Cortes idempotentes y mora separada; compras fuera de orden, AUD-03 |
| §6.b del informe | Ayuda electrónica por campo | CUMPLE | Campos generados con ayuda; apertura por botón/foco y guía de pantalla ejecutadas |
| Hito 2, §9 | Login y operaciones registradas en BD | CUMPLE | Tres perfiles; lectura SQL independiente y registros de auditoría |
| Anexo A | 360/30; montos 2 decimales; tasas ≥7; prelación | CUMPLE | Oráculo financiero y pagos persistidos coinciden |
| Exclusiones | Stock e impuestos | NO APLICA | No se tratan como módulos faltantes |
| Entrega | Dirección pública/alojamiento cuando exista despliegue | NO PROBADO | No se desplegó ni se autenticó contra servicios remotos |

### Trazabilidad RF → HU → pantalla → algoritmo → resultado

| RF / HU del Hito 1 | Pantallas | Algoritmo | Función y casos ejecutados | Estado |
|---|---|---|---|---|
| RF-01 / HU-01 | P01 | — | Login, perfil incorrecto, primer cambio, cuenta inactiva, errores genéricos, bloqueo de intentos | CUMPLE |
| RF-02 / HU-01 | P01 y menús | — | Rutas administrativas 403; recursos ajenos 404; logout y revocación | CUMPLE |
| RF-03 / HU-02,03 | P14–P15 | — | Afiliación de bodega/spa; duplicado; baja/reactivación; reasignación de administrador | CUMPLE |
| RF-04 / HU-04 | P16 | — | Crear, desactivar, reactivar y restablecer; falta contexto de negocio/filtros del diseño | CUMPLE PARCIALMENTE |
| RF-05 / HU-05 | P05, P05a, P05b | 7.11 | Productos/servicios, precios, imagen, baja y duplicados; P05a ausente | CUMPLE PARCIALMENTE |
| RF-06 / HU-06 | P03 | — | Alta, edición, duplicados, estado y portal; nombre con espacios admitido | CUMPLE PARCIALMENTE |
| RF-07 / HU-07 | P04 | 7.1,7.2 | Efectiva/nominal, USD/PEN, versiones; venta previa conserva calendario y mora | CUMPLE |
| RF-08 / HU-10 | P02,P03,P06 | 7.3 | Capital y disponibilidad correctos en API/SQL; moneda incorrecta en portal | CUMPLE PARCIALMENTE |
| RF-09 / HU-08 | P06 | 7.11 | Venta UI → PostgreSQL; reintento tras perder respuesta; caso límite 500 | CUMPLE PARCIALMENTE |
| RF-10 / HU-08 | P06 | 7.4,7.8 | Antes, exactamente y un segundo después del corte; gracia del ejemplo | CUMPLE |
| RF-11 / HU-08,11 | P06,P07,P12 | 7.5,7.6 | Filas francesas correctas; estado de cuota inconsistente entre módulos | CUMPLE PARCIALMENTE |
| RF-12 / HU-10 | P06a | 7.3 | Rechazo por exceso; simultaneidad; ninguna venta persistida al rechazar | CUMPLE |
| RF-13 / HU-12 | P08 | 7.10 | Pago parcial 409; completo con vuelto; duplicado rechazado | CUMPLE |
| RF-14 / HU-13 | P08,P12 | 7.9 | Mora efectiva y nominal en batería/oráculo; 10 días y 14 días adicionales | CUMPLE |
| RF-15 / HU-12 | P08 | 7.10 | Imputación mora → compensatorio → capital verificada en SQL | CUMPLE |
| RF-16 / HU-14 | P09 | 7.10,7.11 | Cadena de saldos consistente; moneda histórica y CSV incorrectos | CUMPLE PARCIALMENTE |
| RF-17 / HU-15 | P10,P13 | 7.12 | Fotografía histórica, repetición y recuperación; orden de compras incorrecto | CUMPLE PARCIALMENTE |
| RF-18 / HU-17 | Formularios | — | Ayudas del campo y de pantalla, teclado, foco y Escape | CUMPLE |
| RF-19 / HU-16 | P11–P13 | 7.6,7.12 | Consulta propia actualizada y sin botones de pago en línea; fallos de moneda/estado | CUMPLE PARCIALMENTE |
| RF-20 / HU-18 | Operaciones | 7.10,7.11 | Auditoría de altas, modificaciones, ventas, pagos, cortes y accesos denegados | CUMPLE |

### Requisitos no funcionales

| RNF | Estado | Evidencia y alcance |
|---|---|---|
| 01 Precisión | CUMPLE | 466 casos independientes y batería; límite de almacenamiento se trata en AUD-05 |
| 02 Login, hash, HTTPS, permisos | CUMPLE PARCIALMENTE | Controles locales probados; HTTPS y proxy del hosting NO PROBADOS |
| 03 Trazabilidad | CUMPLE | SQL y pruebas transaccionales de la batería; 183 eventos en la fotografía final |
| 04 Ayuda, errores, adaptabilidad | CUMPLE PARCIALMENTE | 51 capturas, teclado y formularios; AUD-07/AUD-08 |
| 05 Consultas <2 s | CUMPLE EN CARGA PROBADA | Prueba de rendimiento de la batería aprobada: 60 clientes, 240 ventas. Tabla adicional con 85 clientes: carga observada 95 ms y búsqueda correcta; no es un benchmark de hosting |
| 06 Integridad | CUMPLE PARCIALMENTE | FK, CHECK, rollback, concurrencia e invariantes aprobados; AUD-05 es una validación de rango faltante, sin escritura parcial |
| 07 Respaldo diario y programador de cortes | CUMPLE PARCIALMENTE | Restauración aislada y pruebas del programador aprobadas; tarea diaria de este equipo y configuración efectiva en hosting NO PROBADAS |
| 08 Privacidad | NO PROBADO | Se revisaron controles técnicos de acceso; no se certificó cumplimiento legal/organizativo, contratos, avisos ni retención |

### Pantallas y variantes P01–P16

Las carpetas `evidencias/plataforma/pantallas/`, `negocio/pantallas/` y `cliente/pantallas/` contienen cada pantalla en los tres tamaños. Las capturas de flujos conservan estados adicionales.

| Pantalla | Perfil / implementación | Operación o estado comprobado | Resultado / evidencia adicional |
|---|---|---|---|
| P01 | Todos, `index.html` | Tres perfiles, campos vacíos al cambiar, inválidos, perfil incorrecto, recuperación, primer ingreso | CUMPLE; `acceso/01-perfiles-escritorio.png`, `02-perfil-incorrecto.png` |
| Adicional | Todos, `cambiar-clave.html` | Cambio temporal obligatorio y API bloqueada antes de cambiar | CUMPLE; recorrido propio y batería |
| P02 | Negocio, `panel.html` | Vacío, cartera, próximos cobros, vencidas y ventas | PARCIAL; `negocio/01-panel-vacio.png`; falta gráfico del Hito 1 |
| P03 | Negocio, `clientes.html` | Alta/edición, portal, estado, duplicados, 85 filas, búsqueda/filtros | PARCIAL; `09-cliente-sin-nombre.png`, `14-busqueda-85-clientes.png` |
| P04 | Negocio, `condiciones.html` | Nominal/efectiva, versión, límite, moneda y calendario | CUMPLE; `10-versiones-condiciones.png` |
| P05 | Negocio, `productos.html` | Catálogo, imagen/placeholder, filtros, producto/servicio | CUMPLE en operaciones base; `02-catalogo.png` y batería |
| P05a | Negocio, detalle de catálogo | Selección/consulta ampliada del producto del diseño | NO CUMPLE respecto del Hito 1; AUD-10 |
| P05b | Negocio, editor de catálogo | Obligatorios, precios, edición, imagen en acción separada | CUMPLE; captura móvil de batería `suite-3ab/08-formulario-servicio-movil.png` |
| P06 | Negocio, `venta.html` | Venta completa, simulación, cuotas, reintentos y condición histórica | PARCIAL; `03-simulacion-enunciado.png`; AUD-05 |
| P06a | Negocio, rechazo de venta | Exceso, cliente/producto inactivo, clave reutilizada | CUMPLE; casos adicionales y batería; no se exige una página separada para rechazar |
| P07 | Negocio, `cronograma.html` | Filas, fechas, redondeo, consulta después de recargar | PARCIAL; `04-cronograma-enunciado.png`, `07-cronograma-vencido-pendiente.png` |
| P08 | Negocio, `pagos.html` | Parcial, mora, completo, vuelto, duplicado e historial | CUMPLE; `06-pago-mora-prelacion.png` |
| P09 | Negocio, `cuenta-corriente.html` | Cargos, abonos, saldo, CSV, cambio de moneda | PARCIAL; `05-historia-usd-rotulada-pen.png` |
| P10 | Negocio, `estado-cuenta.html` | Generación/repetición, fotografía, mora, orden y exportación | PARCIAL; `11-compras-fuera-orden-fecha.png` y batería de impresión |
| P11 | Cliente, `portal.html` | Resumen, cuenta nueva USD, cambio de moneda, invitaciones y dos negocios | PARCIAL; `cliente/01-usd-sin-compras.png`, `02-moneda-despues-cambio.png`, `05-multiples-negocios.png` |
| P12 | Cliente, `cuotas.html` | Ventas propias, cronograma, pagada/pendiente/vencida | PARCIAL; `03-cuota-vencida-pendiente.png` frente a `04-misma-cuota-vencida.png` |
| P13 | Cliente, obligaciones/cuenta corriente/estado | Historial, mora, estados y exportaciones sin pago en línea | PARCIAL por moneda histórica; las tres vistas están implementadas |
| P14 | Plataforma, `panel.html` | Inicio vacío, usuarios por perfil y afiliaciones | PARCIAL respecto del diseño; falta distribución de clientes por negocio |
| P15 | Plataforma, `negocios.html` | Dos rubros, afiliación, edición, duplicado, baja/reactivación y administrador | CUMPLE; `plataforma/02-dos-sectores.png` |
| P16 | Plataforma, `usuarios.html` | Alta, estado y restablecimiento; datos de asociación/filtros ausentes | PARCIAL; AUD-12 |

El detalle de las 75 entradas y las 51 revisiones de tamaño se entrega además en `MATRIZ_CASOS.csv`. Los casos originales ejecutados se enumeran en `INVENTARIO_SUITE.csv`.

## C. Problemas encontrados y reproducción

### AUD-01 — Alta — El historial cambia de moneda y el CSV exporta esa moneda incorrecta

**Módulo:** cuenta corriente del negocio y del cliente. **Fuente:** enunciado §3, RF-16/RF-19.

**Reproducción:**

1. Crear una condición USD para un cliente, con línea 2,000 y TEA 24 %.
2. Vender un servicio de USD 100 el 15/09, con corte 20 y pago 26; cobrar USD 100.66.
3. Sin deuda pendiente, registrar una nueva condición PEN para el mismo cliente.
4. Abrir su cuenta corriente y descargar CSV.

**Esperado:** la venta y el pago históricos conservan USD. Los movimientos de distintas monedas se distinguen, sin reinterpretar el importe ni convertirlo implícitamente.

**Obtenido:** la venta USD 100, el interés USD 0.66 y el pago USD 100.66 aparecen como soles; el CSV registra `PEN` en esas filas. La venta original sigue siendo USD en PostgreSQL. El defecto es de representación y exportación, no una conversión financiera autorizada.

**Evidencia:** `evidencias/negocio/05-historia-usd-rotulada-pen.png`, `exportaciones/cuenta-usd-rotulada-pen.csv`, casos `MONEDA-HISTORIA` y `CSV-CONSERVA-MONEDA-HISTORICA`.

**Origen:** `frontend/js/finanzas.js:194` aplica `mon.cuenta` a todos los movimientos; línea 202 exporta esa misma moneda. `backend/app/api/esquemas.py:523` no devuelve moneda por movimiento.

**Recomendación:** transportar o resolver la moneda original de cada movimiento/venta/pago y conservarla al imprimir/exportar. Definir la presentación de saldos por moneda sin modificar ni reescribir importes históricos. Añadir una prueba de venta → pago → cambio de moneda → consulta/CSV para ambos perfiles.

### AUD-02 — Alta — El portal deduce la moneda de una venta y presenta una línea en la moneda equivocada

**Módulo:** P11, resumen del cliente. **Fuente:** RF-08/RF-19.

**Reproducción:** crear cliente con condición USD y línea 2,000, habilitar portal e ingresar antes de realizar compras. Alternativamente, liquidar su deuda USD, cambiar la condición a PEN y volver al portal sin crear otra venta.

**Esperado:** el crédito disponible usa la moneda de la condición vigente. Los importes históricos conservan su moneda propia.

**Obtenido:** sin ventas muestra `S/ 2,000.00`, aunque la API devuelve USD. Después de pasar a PEN conserva `USD 2,000.00` por la venta histórica. Afecta tanto los indicadores superiores como la tarjeta de cuenta.

**Evidencia:** `evidencias/cliente/01-usd-sin-compras.png`, `02-moneda-despues-cambio.png`; casos `MONEDA-PORTAL-SIN-VENTAS`, `PORTAL-MONEDA-CAMBIO`.

**Origen:** `frontend/js/ventas.js:52`, `ventas.find(...).moneda || 'PEN'`; se reutiliza en líneas 54–57.

**Recomendación:** usar la moneda vigente de la cuenta para línea/disponibilidad y la moneda de la operación para sus obligaciones. No inferirla de la presencia o el orden de ventas.

### AUD-03 — Media — El listado de pago incumple el orden cronológico de las compras

**Módulo:** P10/P13, cortes. **Fuente:** enunciado §6: compras ordenadas por fecha; RF-17.

**Reproducción:**

1. Cliente con TEA 24 %, corte día 20 a las 18:00, pago día 26.
2. Venta A en tres cuotas el 15/09 por 1,000; primera cuota 26/10.
3. Venta B en pago único el 16/09 por 1,000; vencimiento 26/09. Mantener ambas sin pagar.
4. Generar el corte del 20/10 y abrir su detalle.

**Esperado:** compra del 15/09 antes de la compra del 16/09, manteniendo separadas obligaciones e intereses.

**Obtenido:** estado #4: primero venta #8 del 16/09 y luego venta #7 del 15/09. Se privilegia el vencimiento del 26/09 frente al del 26/10. Los totales aritméticos de ese estado son consistentes.

**Evidencia:** `evidencias/orden-compras-corte.json`, `negocio/11-compras-fuera-orden-fecha.png`.

**Origen:** `backend/app/servicios/cortes.py:86` ordena por vencimiento antes de la fecha de compra; la lista `elegibles` de línea 116 conserva ese orden. La comprobación existente en `backend/tests/integracion/consistencia.py` también espera vencimiento primero: la batería puede aprobar una regla distinta del enunciado.

**Recomendación:** ordenar los ítems de cada listado por fecha/hora de compra y un desempate estable. Ajustar la prueba para exigir el orden del enunciado; no alterar fechas, mora ni valores históricos ya emitidos sin una decisión de tratamiento del histórico.

### AUD-04 — Media — Una cuota vencida aparece pendiente en el cronograma

**Módulo:** P07/P12 y API de ventas. **Fuente:** RF-11/RF-19.

**Reproducción:** registrar la venta de tres cuotas del ejemplo; consultar el 10/11 una cuota impaga que vence el 26/10, antes de ejecutar de nuevo el generador de cortes. Abrir Mis ventas y cuotas y luego Obligaciones y pagos.

**Esperado:** ambas pantallas identifican la cuota como vencida a la fecha de consulta.

**Obtenido:** cronograma: `PENDIENTE`; obligaciones: `VENCIDA`, 14 días, mora 2.42 y exigible 350.16. El cronograma no presenta la mora actual. Los valores contractuales de la cuota son correctos.

**Evidencia:** `evidencias/cliente/03-cuota-vencida-pendiente.png`, `04-misma-cuota-vencida.png`, `estados-inconsistentes.json`.

**Origen:** `backend/app/servicios/ventas.py:54` presenta las obligaciones ORM guardadas; `frontend/js/ventas.js:5` muestra su estado directamente. `pagos.presentar_obligacion` sí deriva el vencimiento con el reloj. El generador de cortes puede actualizar posteriormente el estado almacenado.

**Recomendación:** derivar el estado de consulta de forma uniforme, manteniendo intacto el cronograma contractual. El arnés tenía el programador desactivado deliberadamente; ejecutarlo periódicamente puede reducir la duración de la inconsistencia, pero no reemplaza una consulta correcta al día.

### AUD-05 — Media — Una simulación válida ofrece una cuota que PostgreSQL no puede guardar

**Módulo:** P06, simulación/registro. **Fuente:** RNF-06 y validación de límites.

**Reproducción:** línea `9,999,999,999.99`; producto `9,900,000,000.00`; TEA 24 %; corte 20, pago 21; compra exactamente el 20/11 a las 18:00; una cuota. Los campos de entrada son aceptados por la API.

**Esperado:** simular y registrar tienen un dominio de valores coherente. Si el esquema no puede almacenar un resultado, se informa antes de confirmar con un error de validación o negocio comprensible.

**Obtenido:** simulación HTTP 200, capital `9,905,917,330.66` y cuota `10,085,091,427.45`; registro HTTP 500 `ERROR_INTERNO`. La columna monetaria admite diez dígitos enteros. La transacción se revierte: la consulta final confirma cero ventas con la clave de este caso.

**Evidencia:** `evidencias/limites-numericos.json`, `postgresql-verificacion.json` → `rechazo_overflow_sin_efecto`.

**Origen:** `backend/app/db/base.py:84`, `MONTO = DecimalEstricto(12, 2)`; `modelos.py:489`; preparación/simulación en `servicios/ventas.py:119` y `:242` sin validar el rango de todos los resultados persistidos.

**Recomendación:** comprobar los límites del esquema para cuotas, intereses, movimientos y totales antes de ofrecer confirmación. Evaluar el rango requerido por el modelo de datos sin modificar las fórmulas aprobadas. Es un caso extremo, no una afirmación de fallo de los créditos pequeños habituales.

### AUD-06 — Media — El nombre obligatorio admite solo espacios

**Módulo:** P03, clientes. **Fuente:** RF-06 y validación de obligatorios.

**Reproducción:** Registrar cliente → nombre con tres espacios → documento nuevo válido → Guardar.

**Esperado:** rechazo junto al campo; no crear un cliente sin nombre utilizable.

**Obtenido:** alta persistida; API devuelve `nombres: "   "`; la tabla y los selectores muestran una identificación vacía. El dato se renombró posteriormente dentro de la base de auditoría para continuar otros recorridos.

**Evidencia:** `evidencias/negocio/09-cliente-sin-nombre.png`; caso `NOMBRE-SOLO-ESPACIOS-RECHAZADO`.

**Origen:** `backend/app/api/esquemas.py:25` y `:197` validan longitud sin normalizar espacios; `servicios/clientes.py:90` persiste el valor recibido.

**Recomendación:** recortar y validar contenido no vacío en servidor y formulario. Revisar otros textos obligatorios que comparten el mismo tipo; la reproducción de este informe corresponde específicamente al nombre de cliente.

### AUD-07 — Baja — Se superponen el icono y el texto de ventas recientes en móvil

**Módulo:** P02. **Fuente:** RNF-04.

**Reproducción:** panel con ventas, ancho 390 px, desplazarse a Ventas recientes.

**Esperado:** icono y texto en áreas separadas.

**Obtenido:** icono entre x=37 y x=71; texto entre x=59 y x≈270, con intersección vertical. Hay unos 12 px de superposición. La verificación de ancho global no detecta este defecto.

**Evidencia:** `evidencias/negocio/pantallas/390-panel.png`; caso `ACTIVIDAD-MOVIL-SIN-SUPERPOSICION`.

**Origen:** reglas `.feed` en `frontend/css/panel.css:72`–`:83`, combinadas con la presentación a ancho reducido.

**Recomendación:** revisar la colocación en la cuadrícula a ese ancho y conservar un carril para el icono. Volver a comprobar nombres largos e importes.

### AUD-08 — Baja — Texto secundario pequeño con contraste insuficiente

**Módulo:** pie de aplicación/acceso. **Fuente:** RNF-04; referencia complementaria de accesibilidad.

**Reproducción:** inspeccionar el pie: texto de 12.5 px, RGB(100,113,108), token `#64716c`.

**Esperado:** contraste mínimo 4.5:1 para texto normal, según el criterio de referencia WCAG AA.

**Obtenido:** incluso contra negro puro el contraste máximo es aproximadamente **4.12:1**. Contra los fondos verdes oscuros de la aplicación es menor. No se generaliza el fallo a todos los textos ni a controles deshabilitados.

**Evidencia:** estilos computados y cálculo en el caso `CONTRASTE-TEXTO-SECUNDARIO`; capturas de acceso y páginas.

**Origen:** `frontend/css/tokens.css:29`, `app.css:234`, `login.css:43`.

**Recomendación:** aclarar el tono del texto secundario utilizado para información legible. Criterio consultado: [W3C, contraste mínimo](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html).

### AUD-09 — Alta — La prueba de respaldos no respeta el contenedor de la conexión de pruebas

**Módulo:** infraestructura de auditoría/pruebas. **Impacto:** una batería aparentemente aislada puede ejecutar herramientas de respaldo y limpieza en otro contenedor.

**Reproducción:** configurar `TEST_DATABASE_URL` contra un PostgreSQL nuevo en 55439 y ejecutar la batería. `test_respaldos.py` llama a scripts sin `-Contenedor`, y su limpieza usa explícitamente `creditpyme-postgres`.

**Esperado:** todas las operaciones de la prueba, incluidos respaldos/restauraciones/limpieza, se dirigen al PostgreSQL aislado seleccionado y comprueban ese destino.

**Obtenido:** la prueba usó el contenedor original. Falló en esa ejecución por `Get-FileHash` no reconocido en el proceso hijo; después el cmdlet fue localizado correctamente en PowerShell 5.1. No se atribuye ese fallo transitorio a la lógica financiera. El script dirigido explícitamente al contenedor nuevo sí restauró las 15 tablas correctamente.

**Evidencia:** `evidencias/suite.log`, fallo en `suite.xml`, `respaldo-aislado.log`.

**Origen:** `backend/tests/integracion/test_respaldos.py:27`, `:33` y llamadas a `_ps`; valor por defecto en `database/scripts/respaldo.ps1:26`.

**Recomendación:** parametrizar y validar el contenedor efectivo para todas las operaciones. Antes de repetir la batería completa, resolver este aislamiento o excluir de forma explícita esa prueba y validar el respaldo con el destino seguro. Es un bloqueo de seguridad de la verificación automatizada; no demuestra que el respaldo de la aplicación sea defectuoso.

### AUD-10 — Baja — Falta el detalle de catálogo P05a

**Módulo:** P05a. **Fuente:** Hito 1 §6.2; no es una exigencia de usar datos ficticios.

**Reproducción:** comparar `prototipo-v3/negocio/productos.html` con el catálogo actual; seleccionar un producto para consultar su imagen ampliada y descripción completa.

**Esperado según Hito 1:** panel de consulta ampliada con descripción, imagen, proveedor, modalidad y acciones.

**Obtenido:** tabla con Editar, Imagen y Baja/Reactivar; el detalle completo se consulta entrando en edición. No hay equivalente de consulta a P05a. Los datos se guardan; no se afirma que se hayan perdido en BD.

**Evidencia:** `evidencias/referencia/negocio-productos.png`, `negocio/pantallas/1440-productos.png`; prototipo `productos.html:54`; actual `frontend/js/administracion.js:109` y `:125`.

**Recomendación:** restituir una consulta de detalle o documentar y aceptar formalmente la sustitución del diseño. Las imágenes de productos de demostración no deben reintroducirse como datos reales.

### AUD-11 — Baja — Los paneles no conservan parte de la información diseñada en el Hito 1

**Módulos:** P02 y P14. **Fuente:** descripciones del Hito 1 §6.2.

**Reproducción:** abrir el panel del negocio y el resumen de plataforma, comparándolos con las referencias.

**Esperado según Hito 1:** vencimientos por mes/cliente en P02 y clientes por negocio en P14.

**Obtenido:** P02 conserva indicadores y próximos cobros, pero omite el gráfico/alternancia; P14 muestra usuarios por perfil y claves temporales, sin distribución de clientes por negocio. Los datos ficticios del gráfico anterior no son una obligación; la función informativa diseñada sí es la diferencia identificada.

**Evidencia:** `evidencias/referencia/negocio-panel.png`, `referencia/plataforma-panel.png`, capturas actuales de ambos paneles. `frontend/js/administracion.js:12` y `:41` frente a `prototipo-v3/negocio/panel.html:83` y `plataforma/panel.html:39`.

**Recomendación:** decidir explícitamente la paridad del Hito 1 y, si se mantiene, alimentar esas vistas con datos reales. No bloquear las operaciones financieras por la ausencia de un gráfico aislado.

### AUD-12 — Media — Usuarios carece del negocio asociado y los filtros del diseño

**Módulo:** P16. **Fuente:** Hito 1, P16.

**Reproducción:** afiliar dos negocios e ingresar en Usuarios y accesos; intentar distinguir el negocio de cada administrador o filtrar por perfil/estado.

**Esperado según Hito 1:** contexto de negocio y filtros que ayuden a administrar accesos.

**Obtenido:** columnas Correo, Perfil, Estado, Contraseña y Acciones; búsqueda textual, sin asociación de negocio ni filtros específicos. Los permisos del servidor siguen funcionando, pero aumenta el riesgo de restablecer o desactivar una cuenta equivocada al administrar varias tiendas.

**Evidencia:** `evidencias/plataforma/pantallas/1440-usuarios.png`; prototipo `plataforma/usuarios.html:33`–`:38`; actual `frontend/js/administracion.js:73`–`:76`.

**Recomendación:** presentar asociaciones reales y filtros consistentes con el diseño. Mantener la creación de cuentas cliente desde su ficha: eso es una decisión de autorización válida, no una regresión que deba revertirse.

### AUD-13 — Baja — La documentación de estado no describe de forma uniforme el commit actual

**Módulo:** documentación de preparación/entrega.

**Reproducción:** comparar README raíz, backend/README y la matriz de entrega con el esquema 0006, las rutas y los resultados actuales.

**Esperado:** una descripción verificable de qué está implementado, qué fue probado, en qué rama y con qué limitaciones.

**Obtenido:** README raíz mantiene integración visual de pagos/mora/cortes pendiente; backend menciona 0005; la matriz de entrega se refiere a otra rama y marca cumplimiento completo de puntos con fallos reproducibles. `decisiones.md` conserva pasajes de respaldo programado activado y otros que aún dicen pendiente.

**Evidencia:** archivos citados del commit auditado, diagnóstico de `/salud` en 0006 y resultados de esta auditoría.

**Recomendación:** reconciliar la documentación después de decidir las correcciones, sin alterar ahora el informe académico ni reemplazar evidencia nueva con afirmaciones históricas de 749 pruebas aprobadas.

### AUD-14 — Baja — «Total exigible hoy» incluye cuotas que vencen en meses posteriores

**Módulo:** P08 y resumen del portal. **Fuente:** claridad de la información financiera, RNF-04.

**Reproducción:** abrir Obligaciones y pagos al 10/11 para la venta del ejemplo, con primera cuota vencida el 26/10 y las otras dos con vencimientos 26/11 y 26/12.

**Esperado:** distinguir claramente el total restante del cronograma de lo vencido o que vence a la fecha consultada.

**Obtenido:** el indicador «Total exigible hoy» muestra 1,045.65: suma 350.16 de la cuota vencida con mora y 695.49 de dos cuotas futuras. La ayuda describe la suma de todas las obligaciones pendientes, pero la etiqueta principal no comunica esa distinción. No es una diferencia aritmética ni se presupone que deba prohibirse un pago anticipado.

**Evidencia:** `evidencias/negocio/pantallas/1440-pagos.png`, `exigible-hoy.json`, datos capturados en `estados-inconsistentes.json`.

**Origen:** `backend/app/servicios/pagos.py`, `listar_obligaciones`, agrega todas las pendientes; `frontend/js/finanzas.js`, `resumenCuenta`, rotula el agregado como exigible hoy. El portal reutiliza ese total.

**Recomendación:** denominarlo «Total pendiente del cronograma» si se conserva su significado actual, o presentar por separado lo vencido/a la fecha y las cuotas futuras. No cambiar las fórmulas o reglas de pago del Hito 1 para resolver un problema de comunicación.

## D. Comparación con el prototipo y clasificación de diferencias

| Elemento | Clasificación | Evaluación |
|---|---|---|
| Identidad oscura verde/carbón, logotipo, tipografías declaradas, tarjetas e iconos | Preservado | Coherencia visual general; defectos puntuales AUD-07/AUD-08 |
| Acceso por perfiles | Implementación real | La selección solo muestra formulario; el servidor verifica cuenta y perfil |
| Correos/contraseñas precargados y accesos rápidos de revisión | Exclusivo demo eliminado correctamente | No es un defecto; se comprobaron campos vacíos y ausencia de atajos demo en la app |
| Clientes/productos/ventas ficticios al abrir | Exclusivo demo eliminado correctamente | Base nueva vacía es el estado esperado; no se propone sembrar esos datos en producción |
| Cálculos y confirmaciones simuladas | Sustituidos por operaciones reales | FastAPI/PostgreSQL, sesiones, versiones, cronogramas y auditoría |
| Recuperación mediante enlace por correo | Diferencia justificada/documentada | `decisiones.md` adopta clave temporal administrativa; el enunciado no impone SMTP |
| Cliente sin botón de pago en línea | Diferencia correcta | Pago presencial registrado por el negocio; no hay botón engañoso de pago digital |
| Productos sin imagen propia | Estado válido | Placeholder neutro; carga real de imágenes probada en la batería |
| P05a, información de paneles y asociación de usuarios | Diferencias del Hito 1 por resolver | AUD-10/AUD-11/AUD-12; no confundir función diseñada con sus datos ficticios |
| Paneles iniciales en cero | Comportamiento correcto | Validado antes de crear ventas/clientes |
| Portal repartido en cinco vistas y cambio de contraseña separado | Ampliación funcional | Mantiene los objetivos de consulta; hay errores de moneda/estado que sí requieren corregir |
| Inventario, stock, impuestos, autorregistro irrestricto y pagos en línea | Fuera del alcance exigido o decisión documentada | No se incluyen como defectos por ausencia |

## E. Auditoría financiera independiente

### Método y fórmulas

`herramientas/finanzas_independiente.py` calcula expectativas propias con `Decimal`, precisión 60 y redondeo HALF_UP. No usa funciones del motor para producir los valores esperados. Después invoca el motor para comparar. Compara también las respuestas persistidas del ejemplo oficial y de una venta en pago único. No limita la verificación a un HTTP 200.

- Efectiva para d días: `i_d = (1 + TE_p)^(d / D_p) - 1`.
- Nominal capitalizable cada D_c días: `i_d = (1 + j × D_c / D_p)^(d / D_c) - 1`.
- Gracia total: `P' = Redondear2(P × (1 + i_g))`.
- Cuota francesa: `R = Redondear2(P' × i / (1 - (1+i)^(-n)))`; si `i=0`, `Redondear2(P'/n)`.
- Cada fila: interés redondeado sobre saldo, amortización = cuota − interés y saldo final = saldo − amortización. Última amortización = saldo restante.
- Pago único: capital e interés del plazo hasta la fecha de pago asignada.
- Mora: `Redondear2(V × ((1 + TEM_mora)^(dm/30) - 1))`, o su equivalente nominal; base V = capital exigible + compensatorio.
- Prelación: mora, compensatorio, capital. Importe entregado − aplicado = vuelto.
- Convención 30/360 del Hito 1, incluido tratamiento de fin de febrero y días 31. Fechas reales de vencimiento se ajustan al calendario y no se sustituyen por fechas inexistentes.

### Desglose de los 466 casos

| Grupo | Casos | Alcance |
|---|---:|---|
| Conversiones de tasas | 128 | Nominal/efectiva, ocho períodos, 0/1/11/23/30/59/360/720 días |
| Cronogramas y redondeo | 305 | Casos fijos y 300 deterministas, 1–36 cuotas, tasa cero, capital pequeño/grande e inviabilidad por céntimos |
| Días comerciales | 24 | Febrero, 31, años comunes/bisiestos y siglos 2100/2400 |
| Instante del corte | 3 | Un segundo antes, exactamente y un segundo después |
| Mora | 3 | 10 días, 14 días y un importe pequeño |
| Respuestas reales de API | 3 | Capital y filas del ejemplo oficial; total de pago único |
| **Total** | **466** | **Todos coinciden** |

### Ejemplo del enunciado ejecutado en la aplicación

Se tomó P=1,000 y TEA=24 % para dar valores numéricos al ejemplo oficial, que fija fechas pero no ese importe/tasa. Compra 15/09/2026, corte 20/09 a las 18:00, pago 26/09, tres meses.

**Gracia:** 11 días. **Capital:** 1,006.59. **Tasa mensual presentada:** 1.808758248 %. **Primera cuota:** 26/10; no se cobra una cuota francesa el 26/09.

| Cuota | Vencimiento | Saldo inicial | Interés | Amortización | Cuota | Saldo final | Esperado/API |
|---|---|---:|---:|---:|---:|---:|---|
| 1 | 26/10/2026 | 1,006.59 | 18.21 | 329.53 | 347.74 | 677.06 | Igual |
| 2 | 26/11/2026 | 677.06 | 12.25 | 335.49 | 347.74 | 341.57 | Igual |
| 3 | 26/12/2026 | 341.57 | 6.18 | 341.57 | 347.75 | 0.00 | Igual |

Evidencia: `venta-enunciado.json`, `negocio/03-simulacion-enunciado.png`, `04-cronograma-enunciado.png`.

### Otros resultados reales

| Caso | Esperado y obtenido |
|---|---|
| Corte 20/09 17:59:59 y 18:00:00 | Pago 26/09; seis días de financiamiento |
| Corte 20/09 18:00:01 | Pago 26/10; 36 días de financiamiento |
| Pago único 1,000, 11 días, TEA 24 % | Interés 6.59; vencimiento 1,006.59 |
| Ese pago único abonado 06/10 | 10 días de mora; 5.01; exigible 1,011.60 |
| Entrega 1,020 | Mora 5.01 → compensatorio 6.59 → capital 1,000; vuelto 8.40 |
| Entrega parcial 1 | 409; sin registro financiero de pago |
| Duplicar ese pago completo | 409; sigue existiendo un solo pago de la obligación |
| Tasa cero, P=1,000, n=3, línea=1,000 | 333.33, 333.33, 333.34; saldo cero; crédito disponible cero |
| Dos ventas simultáneas distintas con esa línea | Una 201 y otra 409; no supera el límite |
| Misma clave de venta simultánea | 200/201 con el mismo ID; no duplica la operación |
| Cambiar tasas y corte posteriormente | Venta anterior conserva TEA 24 %, corte 20 y mora original 1.5 % mensual |
| Primera cuota del ejemplo al 10/11 | Mora 14 días = 2.42; exigible 350.16; discrepancia de estado visual en AUD-04 |

### Trazabilidad de algoritmos del apartado 7

| Algoritmo H1 | Implementación | Evidencia actual | Estado |
|---|---|---|---|
| 7.1 Períodos | `finanzas/periodos.py` | 128 conversiones y unitarias | CUMPLE |
| 7.2 Tasa efectiva por días | `finanzas/tasas.py` | Oráculo nominal/efectiva | CUMPLE |
| 7.3 Límite | `validaciones.py` | Igualdad, exceso y concurrencia en API | CUMPLE |
| 7.4 Gracia | `gracia.py` | Capital 1,006.59 y caso oficial | CUMPLE |
| 7.5 Cuota francesa | `frances.py` | 305 cronogramas | CUMPLE |
| 7.6 Cronograma | `frances.py` | Todas las filas, ajuste final y saldo cero | CUMPLE matemáticamente; presentación de estado parcial |
| 7.7 Pago único | `pago_unico.py` | 1,006.59; casos TEA/TN de la batería | CUMPLE |
| 7.8 Ciclo | `fechas.py` | Frontera completa del corte y pruebas de calendario | CUMPLE |
| 7.9 Mora | `mora.py` | 5.01, 2.42 y casos TEA/TN de la batería | CUMPLE |
| 7.10 Pago | `pagos.py`, `servicios/pagos.py` | Prelación, vuelto, rechazo y duplicados | CUMPLE |
| 7.11 Venta completa | `operaciones.py`, `servicios/ventas.py` | Registro y reintento correctos; rango no persistible | CUMPLE PARCIALMENTE |
| 7.12 Estado al corte | `servicios/cortes.py` | Idempotencia e históricos; orden distinto del enunciado | CUMPLE PARCIALMENTE |

No se encontró una diferencia al céntimo en los cálculos ejecutados. **Eso no elimina AUD-01/AUD-02/AUD-05:** una fórmula correcta puede mostrarse con moneda incorrecta o producir un resultado que el esquema no admite.

## F. Pruebas, integración, seguridad y límites

### Qué cubre la batería y qué dejó fuera

El XML registra 228 casos fuera de `integracion` y 521 de integración. Cubren tasas/fechas/redondeo, autenticación y JWT, perfiles, gestión, transacciones, imágenes, restricciones, migraciones, ventas, pagos, cortes históricos/programados, concurrencia, rendimiento y dos recorridos de navegador. `INVENTARIO_SUITE.csv` permite revisar cada caso y su resultado original.

La cifra previa de 749 pruebas no detectaba los cambios de moneda del portal/cuenta corriente, la comparación entre estado derivado y estado del cronograma, el orden cronológico exigido por el enunciado, la simulación que excede columnas de salida ni la superposición móvil. El verificador de consistencia incluso comparte el orden de vencimiento de los cortes; eso explica por qué ese defecto puede coexistir con pruebas aprobadas.

La primera ejecución tuvo un error de invocación de `--basetemp` y no llegó a ejecutar pruebas. Se corrigió la invocación. En la ejecución efectiva, tres tests de imágenes fallaron porque el temporal se ubicó dentro del repositorio; sus propias aserciones exigen medios fuera de él. Repetidos con temporal externo: **3 aprobados**. Esto fue un problema del arnés de esta auditoría, no un defecto de imágenes de CreditPyme.

No se reescribieron expectativas ni se modificaron los tests originales para obtener aprobaciones. La prueba de respaldo conserva su fallo original en XML/log; el control adicional dirigido al contenedor nuevo se informa por separado. El arnés entregado excluye esa prueba peligrosa en futuras repeticiones hasta parametrizar su destino.

### Evidencia de integración y persistencia

Los recorridos crearon negocios/clientes desde formularios, ventas y pagos reales, y comprobaron su lectura con recargas y sesiones de otros perfiles. Las lecturas SQL posteriores usan una conexión nueva en transacción de solo lectura y verifican:

- Venta → detalle → obligaciones; sumas de amortización iguales al capital financiado.
- Pago único por obligación; capital, compensatorio, mora y vuelto coherentes.
- Movimientos ordenados y saldo resultante de cada cargo/abono.
- Crédito utilizado calculado sobre capital pendiente.
- Fotografías de corte conservadas después de pagos; totales igual a la suma de detalles.
- Venta de límite fallida sin escritura financiera parcial.
- 87 cuentas leídas al final, incluidas las fichas vacías creadas para probar la tabla extensa.

La comprobación de invariantes reutiliza además el verificador del repositorio; se distingue de las fórmulas esperadas independientes. El fallo de orden del listado no desaparece porque ese verificador acepte el orden por vencimiento.

### Seguridad comprobada

| Control | Resultado observado |
|---|---|
| Tres accesos y cambio de perfil | Selección no autentica; campos se vacían; backend rechaza perfil incorrecto |
| Credencial errónea y cuenta inexistente | Ambos 401 con igual mensaje y cuerpo; no se reveló existencia por contenido |
| Cuenta desactivada | 403 después de credencial correcta |
| Clave temporal | Cambio obligatorio; API administrativa bloqueada antes del cambio |
| Limitación de intentos | Cinco fallos; sexto intento 429 |
| Baja/reactivación de negocio | Token previo no vuelve a habilitarse; exige nuevo login |
| Reasignación de administrador | Administrador anterior bloqueado inmediatamente |
| Baja para comprar vs portal | Cliente no puede comprar, conserva consulta autorizada de deuda |
| Negocio A → recursos B | Lectura/escritura probadas con 404; plataforma denegada 403 |
| Cliente → otros clientes/admin | 404/403; no se obtuvo información ajena |
| Cliente de dos negocios | Invitación aceptada por el titular; negocio no puede restablecer clave compartida |
| Logout, Atrás, pestaña sin opener | Revocación backend; Atrás vuelve al acceso; pestaña nueva no hereda la sesión |
| Expiración | Redirección local propia; JWT expirado y reclamos anómalos ejecutados en batería |
| Contenido HTML en nombre | Se mostró escapado; no se ejecutó el marcador de prueba |
| Imagen falsa con cabecera PNG | Rechazo 415; imágenes válidas PNG/JPEG/WebP aprobadas en repetición |
| Respuestas | `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`; error 500 sin SQL ni traza al cliente |

La revisión de código identifica Argon2id, JWT con algoritmo/emisor/audiencia/reclamos validados, contexto consultado en BD y controles transaccionales. No se afirma que una búsqueda estática descarte toda vulnerabilidad.

### Casos bloqueados o no probados

| Caso | Clasificación | Impedimento / comprobación pendiente |
|---|---|---|
| Enmarcado desde otro origen | BLOQUEADO | Las respuestas locales no incluyen CSP ni X-Frame-Options, pero Chrome bloqueó el iframe por Local Network Access. No se declara demostrada una explotación de clickjacking |
| Cabeceras/HTTPS/proxy del hosting | NO PROBADO | No se auditó una instancia pública ni su configuración efectiva |
| Ataque de volumen/agotamiento de recursos | NO PROBADO | No se hicieron pruebas de denegación de servicio |
| Caída real de PostgreSQL/proceso durante un commit | NO PROBADO en recorrido adicional | Se simularon fallos de red y pérdida de respuesta; las pruebas transaccionales de la batería no equivalen a todas las caídas físicas posibles |
| Respaldo diario programado de esta PC y recuperación ante desastre remoto | NO PROBADO | Se verificó script/restauración local aislada; no se cambió el Programador de tareas ni servicios remotos |
| Otras zonas horarias y navegadores | NO PROBADO de extremo a extremo | Recorrido adicional Chrome de escritorio/móvil emulado en America/Lima; batería Edge y pruebas de fechas/zonas del repositorio |
| Miles de clientes/ventas e historial de varios años | NO PROBADO | Se probó tabla de 85 clientes y carga de batería 60 clientes/240 ventas; no se extrapola a escala arbitraria |
| Cumplimiento legal de privacidad | NO PROBADO | Controles de acceso no certifican procesos legales/organizativos |

La ausencia local de `frame-ancestors` es una revisión pendiente de endurecimiento, no un bypass confirmado. La directiva debe evaluarse en la respuesta HTTP del alojamiento: [documentación MDN](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/frame-ancestors).

### Lectura visual y accesibilidad

La identidad general se conserva. En las 51 combinaciones registradas no se detectó desbordamiento horizontal del documento, imágenes rotas ni controles de formulario sin nombre accesible según la comprobación DOM utilizada. Las tablas anchas de tablet conservan desplazamiento horizontal deliberado: en el catálogo se comprobó una zona de 702 px con contenido de 864 px, y se accedió a las acciones desplazándola. Eso no se clasificó como un enlace o botón inaccesible.

Se probaron menú móvil, apertura de ayuda, Escape, foco visible y recorrido del último al primer control del diálogo. Se revisaron pantallas vacías, con datos, inválidas, de error de comunicación y de pago. Los defectos AUD-07/AUD-08 muestran por qué una comprobación de ancho o la ausencia de errores JavaScript no bastan para aprobar la experiencia.

## G. Plan de corrección propuesto

Este plan **no fue implementado**.

| Orden | Acción | Criterio de cierre |
|---|---|---|
| 1 | AUD-01/AUD-02: moneda por cuenta y por operación | Cuenta USD sin ventas, cambio después de pago, historial y CSV correctos en negocio/cliente |
| 2 | AUD-09: aislamiento real del respaldo de pruebas | Ningún subprocess usa un contenedor distinto del configurado; validar el destino antes de restaurar o limpiar |
| 3 | AUD-03: compras cronológicas | Caso mixto 15/09 cuotas + 16/09 único produce ese orden, con mismos totales y mora |
| 4 | AUD-04: estado de cuota uniforme | Cronograma y obligaciones coinciden al vencer, sin depender de ejecutar un corte |
| 5 | AUD-05: dominio de simulación/persistencia | Ningún resultado aprobado por simulación falla por precisión/escala de columnas; rechazo explícito y atómico cuando corresponda |
| 6 | AUD-06 y AUD-12: datos y administración | Espacios no crean nombres vacíos; contexto de negocio visible antes de gestionar accesos |
| 7 | AUD-07/AUD-08/AUD-14: móvil, contraste y textos | Sin superposición a 390/320 px; contraste medido; distinción clara entre total pendiente y vencimientos a la fecha |
| 8 | AUD-10/AUD-11: paridad con el Hito 1 | Restituir vistas con datos reales o documentar una sustitución aceptada del diseño |
| 9 | AUD-13 y nueva verificación | Documentación única y vigente; repetir casos afectados y recorridos completos de los tres perfiles |

**Bloqueos recomendados de salida:** resolver y verificar AUD-01–AUD-06; hacer segura la ejecución de AUD-09 antes de usar nuevamente la batería como evidencia. Completar una revisión del entorno de hosting, HTTPS, respaldos programados y cabeceras antes de declarar preparación operativa. Los problemas visuales y las diferencias de diseño deben tener una decisión explícita para la entrega, aunque no impidan por sí solos registrar una venta.

**Mejoras opcionales, separadas de defectos:** paginación para crecimiento mayor que el probado, filtros más detallados en cronogramas, renovación de sesión según política acordada, recuperación por correo si se decide incorporarla y gráficos adicionales con datos reales. Inventario, impuestos y cobro en línea no se convierten en requisitos por esta auditoría.

## Índice de artefactos y reproducibilidad

- `MATRIZ_CASOS.csv`: casos adicionales y revisión por pantalla/tamaño.
- `INVENTARIO_SUITE.csv`: los 749 casos originales con estado de la primera ejecución y corrección documentada de imágenes.
- `evidencias/`: capturas por perfil/flujo, datos financieros ficticios, XML/log y verificaciones SQL.
- `herramientas/finanzas_independiente.py`: expectativas matemáticas reproducibles.
- `herramientas/verificar_postgresql.py`: comprobaciones de solo lectura, restringidas a la base/puerto de auditoría.
- `herramientas/entorno.py` y `preparar.ps1`: arnés aislado; no son cambios de la aplicación. El contenedor tiene nombre reservado para esta ejecución y el arnés se niega a sobrescribirlo si existe.
- `evidencias/MANIFIESTO_SHA256.csv`: integridad de los archivos entregados.

Las capturas y JSON reflejan momentos diferentes del recorrido, con avances controlados del reloj y versiones posteriores de condiciones. Para reproducir un hallazgo se deben usar sus pasos y fecha, no asumir que todas las capturas corresponden simultáneamente a la fotografía SQL final.

Al cerrar la auditoría se detuvieron los servidores 8017/8019 y únicamente el contenedor nuevo etiquetado para esta ejecución. Se retiraron sus credenciales temporales. Los contenedores originales de 5433 y 55432 continuaron activos. La base de auditoría usaba almacenamiento temporal; para revisar los resultados se conservan las capturas, JSON, matrices y logs, sin depender de que el servidor siga abierto.

**Conclusión técnica:** los tres perfiles completan los recorridos normales y la aritmética probada es correcta. La preparación para despliegue sigue condicionada a corregir la información monetaria, las inconsistencias de estado/listado y los casos de validación identificados. Las pruebas aprobadas constituyen evidencia de cobertura concreta, no un certificado de aplicación terminada.
