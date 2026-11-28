# Pruebas del Hito 2: resultados reales

Todas las pruebas se ejecutan con `pytest` sobre la base aislada `creditpyme_pruebas`, con la integración PostgreSQL obligatoria (`CREDITPYME_INTEGRACION_OBLIGATORIA=1`). Nunca usan la base de desarrollo. Cómo ejecutarlas: [`../../tests/README.md`](../../tests/README.md).

**Resultado de la batería completa: ver [Resumen](#resumen) (actualizado en cada cierre).**

## 1. Casos financieros del Hito 1 (datos de prueba del informe)

Valores esperados tomados del informe del Hito 1 (`backend/tests/casos_hito1.py`). El sistema los reproduce exactamente, al céntimo; la columna «Obtenido» es la salida del motor y de la API.

### Cuotas (método francés, gracia total capitalizada, meses de 30 días)

| Caso | Monto | Tasa compensatoria | Compra | Cuotas | Días de gracia | Capital tras gracia | Cuota | 1.er vencimiento | Obtenido |
|---|---:|---|---|---:|---:|---:|---:|---|---|
| TEA-01 | 2 840.00 | TEA 28.5 % | 05/09/2026 10:00 | 6 | 30 | 2 899.97 | 519.67 (última 519.69) | 05/11/2026 | Igual |
| TEA-03 | 1 200.00 | TEA 30 % | 02/10/2026 09:30 | 3 | 33 | 1 229.21 | 427.98 | 05/12/2026 | Igual |
| TEA-05 | 1 000.00 | TEA 28.5 % | 31/10/2026 10:00 (después del corte) | 3 | 35 | 1 024.68 | 356.09 | 05/01/2027 | Igual |
| TN-01 | 2 000.00 | TNA 24 % cap. mensual | 10/09/2026 10:00 | 4 | 25 | 2 033.28 | 533.99 | 05/11/2026 | Igual |
| TN-02 | 4 500.00 | TNA 18 % cap. trimestral | 15/09/2026 10:00 | 6 | 20 | 4 544.23 | 797.03 | 05/11/2026 | Igual |

### Pago único con mora (tasa moratoria efectiva o nominal)

| Caso | Monto | Tasa | Días de financiamiento | Interés | Total al vencimiento (05/10) | Pago real | Días de mora | Interés moratorio | Total exigible | Obtenido |
|---|---:|---|---:|---:|---:|---|---:|---:|---:|---|
| TEA-02 | 1 500.00 | TEA 24 %, mora TEM 1.5 % | 23 | 20.76 | 1 520.76 | 15/10/2026 | 10 | 7.57 | 1 528.33 | Igual (motor, API y navegador) |
| TN-03 | 1 800.00 | TNA 30 % cap. mensual, mora TNA 12 % cap. mensual | 23 | 34.40 | 1 834.40 | 15/10/2026 | 10 | 6.09 | 1 840.49 | Igual |

### Rechazo por límite de crédito

| Caso | Compra | Límite | Utilizado | Disponible | Exceso | Resultado |
|---|---:|---:|---:|---:|---:|---|
| TEA-04 | 3 200.00 | 5 000.00 | 2 500.00 | 2 500.00 | 700.00 | Rechazada (`VENTA_RECHAZADA`, sin escritura) |
| TN-04 | 6 000.00 | 5 000.00 | 500.00 | 4 500.00 | 1 500.00 | Rechazada |

### Casos adicionales verificados en navegador

| Escenario | Esperado | Obtenido |
|---|---|---|
| Pago de 1 530.00 sobre exigible 1 528.33 (TEA-02) | Imputación 7.57 mora → 20.76 interés → 1 500.00 capital; vuelto 1.67 | Igual, registrado una vez pese al doble clic |
| Pago parcial 1 528.32 | Rechazo | Bloqueado en el formulario y rechazado por el servidor (`PAGO_PARCIAL`) |
| Estado de cuenta al corte 30/09 (TEA-02) | 1 520.76 (sin mora al corte) | Igual |
| Estado al corte 30/11, cuota 1 de TEA-01 impaga (vence 05/11) | 25 días de mora, 519.67 × (1.015^(25/30) − 1) = 6.49, ítem 526.16 | Igual; mora como ítem separado |
| Reinicio tardío del programador (corte 30/12 generado el 15/01) | Mora al corte: 55 días | Igual; históricos sin cambios |

## 2. Pruebas funcionales de extremo a extremo (navegador real)

Uvicorn + PostgreSQL + Microsoft Edge (Playwright). Datos ficticios con commits reales, comprobados después desde otra conexión SQL.

| Recorrido | Pasos | Resultado |
|---|---|---|
| 3A/3B + cobranza (`test_frontend_navegador.py`) | Plataforma afilia negocio, edita, da de baja/reactiva, gestiona usuarios → Negocio cambia clave temporal, registra cliente, condiciones (2 versiones), producto con imagen, venta en 6 cuotas con rechazo previo por exceso y respuesta obsoleta, cronograma, **pago de la cuota 1**, cuenta corriente, cortes → Cliente cambia clave, ve cronograma y cuota pagada, sin acceso a rutas del negocio → logout revoca el token → móvil 390×844 → expiración | Aprobado, 0 errores JavaScript |
| 3C/3D (`test_frontend_cobranza.py`) | Mora y exigible, pago parcial rechazado, pago completo con vuelto, historial, CSV, cuenta corriente, cortes idempotentes, estado e impresión, estado con mora, cambio de cliente, ayuda, portal del cliente, aislamiento (403/404), móvil, aviso de expiración | Aprobado, 0 errores JavaScript |

## 3. RNF-05: tiempos de respuesta

`test_rendimiento.py` se ejecuta dentro de la batería completa del 28/11/2026, con servidor Uvicorn real y PostgreSQL 16 en Docker sobre el equipo de desarrollo.

- **Carga:** 60 clientes y 240 ventas (pago único y cuotas) registradas por la API, más pagos y estados de cuenta.
- **Método:** 20 repeticiones por consulta (5 en login y pantallas, 3 en pagos).
- **Límite:** 2 s.

| Consulta | p50 | p95 | Máx. |
|---|---:|---:|---:|
| Estado del servicio `/salud` | 5 ms | 8 ms | 8 ms |
| Inicio de sesión (Argon2id) | 62 ms | 68 ms | 68 ms |
| Datos de sesión `/auth/yo` | 7 ms | 12 ms | 12 ms |
| Lista de clientes | 11 ms | 12 ms | 13 ms |
| Crédito de los 60 clientes (una consulta) | 14 ms | 20 ms | 22 ms |
| **Pantalla Clientes** (2 peticiones en paralelo) | **17 ms** | **19 ms** | 34 ms |
| Catálogo | 9 ms | 12 ms | 12 ms |
| Listado de las 240 ventas con cronogramas | 168 ms | 198 ms | 290 ms |
| Ventas de un cliente (pantallas de cobranza) | 17 ms | 22 ms | 23 ms |
| Obligaciones de un cliente, con mora a la fecha | 43 ms | 47 ms | 53 ms |
| Pagos, movimientos o estados de un cliente | 10 ms | 12–13 ms | 15 ms |
| Simulación de venta | 19 ms | 20 ms | 23 ms |
| Registro de pago | 29 ms | 34 ms | 34 ms |
| Portal del cliente: obligaciones | 45 ms | 51 ms | 59 ms |
| Página estática `/app/negocio/pagos.html` | 3 ms | 6 ms | 6 ms |

**Durante los cortes.** Una recuperación de seis meses generó 429 estados en 4,3 s y una segunda ejecución sin novedades tardó 0,8 s.

| Medición durante los cortes | p50 | Máx. |
|---|---:|---:|
| Obligaciones de un cliente | 60 ms | 70 ms |
| Lista de clientes | 15 ms | 21 ms |
| Sesión | 11 ms | 15 ms |
| Pago del primer cliente bloqueado (peor caso) | — | 585 ms |

**Defectos detectados y corregidos con esta medición:**

| Problema | Antes | Después |
|---|---|---|
| La pantalla Clientes hacía 2 peticiones por cliente | 1,6–2,2 s con 60 clientes; superaba los 2 s con carga | Una consulta agregada (`GET /negocio/clientes/credito`): 17 ms |
| El listado de ventas hacía unas 4 consultas por venta | 1,26 s p50 y hasta 1,6 s con 240 ventas | Carga anticipada de cronograma y detalle, y crédito calculado una vez por cliente: 168 ms, con respuesta idéntica (prueba de regresión) |
| Las pantallas de cobranza pedían todas las ventas del negocio solo para conocer la moneda | Todas las ventas | Solo las del cliente (`?id_cliente=`): 17 ms |

**Conclusión:** RNF-05 se cumple con amplio margen. El único caso que crece con el volumen es el listado completo de ventas, a ≈ 0,7 ms por venta; la paginación queda como trabajo futuro.

## 4. Respaldos

`test_respaldos.py`: respaldo de `creditpyme_pruebas`, verificación por restauración (todas las tablas con el mismo número de filas: 15 desde la migración 0006), retención que solo elimina respaldos antiguos con el patrón `creditpyme_*.dump`, restauración en una base nueva (esquema en la última migración), negativa a restaurar sobre una base existente (incluida `creditpyme`) y rechazo de un archivo alterado (SHA-256).

## Resumen

Batería completa del 28/11/2026 (auditoría de integración, rama `hito2-auditoria-integracion`, en un equipo limpio con PostgreSQL 16 en Docker, Edge y Playwright 1.66): **737 pruebas aprobadas, 0 fallidas**, con la integración obligatoria. Incluye las nuevas pruebas de imágenes en PostgreSQL (migración 0006), configuración de producción sin disco efímero y redirección de `/` a `/app/`. Las advertencias son de bibliotecas (cliente de pruebas de Starlette y el aviso de Pillow que la propia prueba de imágenes gigantes provoca a propósito).

Además se simuló el arranque de Render en local (`entorno=produccion`, base nueva, `alembic upgrade head` 0001→0006, cuenta inicial por variables) y se recorrió en Edge: raíz → `/app/`, `/salud` con esquema 0006, `/docs` y `/openapi.json` ocultos (404), cambio de clave temporal obligatorio y panel de plataforma, sin errores de JavaScript.

**Vigente — correcciones de la auditoría independiente (28/11/2026):** 763 pruebas aprobadas, 0 fallidas, 0 omitidas, con integración obligatoria. Se deseleccionó solo la prueba real de respaldo para no ejecutarla sobre el contenedor de desarrollo; esa prueba aprobó 6/6 en un contenedor desechable. Además, 466/466 casos del oráculo financiero independiente. Detalle y matriz de hallazgos en [`estado-actual.md`](estado-actual.md).

Auditoría integral de flujos (28/11/2026, rama `hito2-auditoria-continuacion`): **749 pruebas aprobadas, 0 fallidas** (228 unitarias del motor financiero y 521 de integración con PostgreSQL 16, incluidos los dos recorridos de Playwright en Edge). `test_acceso_perfil_y_resumen.py` cubre el acceso por perfil (el perfil elegido se contrasta con el rol real solo tras una contraseña correcta, sin emitir token si no coincide, y queda auditado como `PERFIL_INCORRECTO`), la ausencia de cuentas publicadas y el resumen de cartera del negocio frente a las obligaciones en PostgreSQL, aislado por negocio. `frontend-e2e.cjs` comprueba además que el formulario aparece vacío al elegir o cambiar de perfil, el rechazo por perfil incorrecto, la recuperación de acceso, los paneles con un negocio recién creado (sin cifras predeterminadas) y los filtros de clientes y catálogo.

La tabla siguiente corresponde al cierre anterior (725 pruebas):

| Grupo | Pruebas |
|---|---:|
| Unitarias: motor financiero, casos del Hito 1, fechas, tasas, contexto decimal y reloj | 228 |
| Integración con PostgreSQL: persistencia, migraciones, API, seguridad, gestión, ventas, pagos, cortes, concurrencia, cortes programados, contratos del frontend | 493 |
| Navegador real con los tres perfiles (2 recorridos) | 2 |
| Rendimiento RNF-05 y respaldos | 2 |
| **Total** | **725** |
