# Presentación (PowerPoint) y video demostrativo

## Presentación: 25 minutos de exposición, 16 diapositivas

El enunciado exige un enfoque académico y comercial con: herramientas, lenguajes, base de datos, servicio de alojamiento, dirección web si está desplegada y requisitos de hardware.

| # | Diapositiva | Contenido | Fuente |
|---|---|---|---|
| 1 | Portada | CreditPyme: el cuaderno de fiados de la bodega, digital y exacto. Curso, sección, grupo | — |
| 2 | Problema | Crédito informal en bodegas: cálculos a mano, errores de mora y fechas, sin trazabilidad | Informe H1 §1 y relación causa-efecto |
| 3 | Solución y perfiles | Plataforma, Negocio y Cliente, con qué hace cada uno | `matriz-cumplimiento.md` |
| 4 | Marco legal | Ley 29571, Ley 29733 y D.S. 016-2024-JUS, Res. SBS 8181-2012 (TCEA), circular BCRP | H1 §5 |
| 5 | Modelo financiero 1 | Conversión TNA → TEA → TEM y base 30/360 | H1 §6.1.c |
| 6 | Modelo financiero 2 | Gracia total capitalizada y cuota francesa: caso TEA-01 (cuota 519.67) | `pruebas.md` |
| 7 | Modelo financiero 3 | Pago único, mora y prelación: caso TEA-02 (1 528.33 → vuelto 1.67) | `pruebas.md` |
| 8 | Costo efectivo | TCEA = TEA sin comisiones: 28.5008 % vs. 28.5 % | `decisiones.md` §3 |
| 9 | Arquitectura | Diagrama navegador → FastAPI → PostgreSQL; seguridad (Argon2id, JWT, permisos, auditoría) | `arquitectura-y-datos.md` |
| 10 | Base de datos | Diagrama E-R, 13 tablas, migraciones, respaldos verificados | `database/design/`, `arquitectura-y-datos.md` |
| 11 | Herramientas | Python 3.13, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16, Docker, HTML/CSS/JS, pytest, Playwright, Git | `arquitectura-y-datos.md` §5 |
| 12 | Demostración (capturas) | Venta y cronograma, mora y pago, estado de cuenta con mora, portal móvil | `tests/evidencias/` |
| 13 | Calidad | 725 pruebas automatizadas; casos del Hito 1 al céntimo; RNF-05 medido | `pruebas.md` |
| 14 | Alojamiento y requisitos | Dirección web (si se despliega) o demostración local; hardware mínimo | `decisiones.md` §6, `arquitectura-y-datos.md` §6 |
| 15 | Decisiones y trabajo futuro | Clave temporal administrativa, cuentas creadas por el negocio, paginación, recuperación por correo | `decisiones.md` |
| 16 | Cierre | Beneficio para el negocio y el cliente; preguntas | — |

Capturas recomendadas (de `tests/evidencias/`):

| Carpeta | Capturas |
|---|---|
| `3a-3b/` | 02 negocios, 03 catálogo, 04 venta validada, 05 cronograma, 05b pago de cuota, 06 cliente móvil |
| `3c-3d/` | 09 obligaciones con mora, 10 detalle del pago, 11 cuenta corriente, 12 estado de cuenta, 13 vista de impresión, 16 estado con mora, 14 y 15 cliente móvil |

## Guion del video: máximo 20 minutos

Preparación:
- Base de demostración con datos ficticios, creada desde la propia interfaz o con una copia restaurada (`restaurar.ps1`). **No usar** `creditpyme_pruebas`, que las pruebas vacían.
- Servidor en `http://127.0.0.1:8000/app/` (o la URL desplegada).
- Resolución 1440×900.
- Ensayar una vez. Cada integrante narra la parte que desarrolló: el enunciado advierte que se evalúa el dominio individual.

| Minuto | Escena | Qué mostrar | Qué decir |
|---|---|---|---|
| 0:00–1:30 | Presentación | Portada, problema y perfiles | Objetivo y alcance |
| 1:30–3:00 | Plataforma | Login, afiliar negocio con su administrador, usuarios | Alta y baja de tiendas (punto 1 del enunciado) |
| 3:00–4:00 | Seguridad | Cambio de clave temporal, permisos, logout | Argon2id, perfiles, auditoría |
| 4:00–6:00 | Negocio: clientes y condiciones | Registrar cliente; condición TEA o TNA con capitalización, moneda, límite, plazo, corte y pago; ayuda «?» | Punto 3; ayuda por campo |
| 6:00–7:00 | Catálogo | Producto con imagen, precios y modalidad | Punto 2 |
| 7:00–9:30 | Venta en cuotas | Simulación, rechazo por exceso de límite, confirmación y cronograma | Punto 4: gracia capitalizada y método francés; comparar con el caso TEA-01 |
| 9:30–10:30 | Venta a pago único | Venta antes y después del corte | Punto 5: compras posteriores al corte pasan al mes siguiente |
| 10:30–13:00 | Cobranza y mora | Obligación vencida con días y mora, intento de pago parcial rechazado, pago completo con vuelto e imputación | Punto 5 y Anexo A: prelación mora → interés → capital |
| 13:00–14:00 | Cuenta corriente | Cargos, abonos, saldo y CSV | Trazabilidad |
| 14:00–15:30 | Corte y estado de cuenta | «Generar cortes vencidos», detalle con compras ordenadas y mora como ítem, imprimir o guardar PDF | Punto 6; tarea automática de cortes |
| 15:30–17:00 | Portal del cliente | Login del cliente, resumen, obligaciones, estados, vista móvil | Solo sus datos (aislamiento) |
| 17:00–18:30 | Calidad | Terminal con `pytest` (resumen), carpeta de evidencias, respaldo verificado | 725 pruebas, RNF-05 y RNF-07 |
| 18:30–20:00 | Cierre | Arquitectura, herramientas, alojamiento y trabajo futuro | Conclusiones |

Si el tiempo se excede, recortar las escenas de 3:00 y 13:00. No recortar las escenas de los puntos 4, 5 y 6 del enunciado.

## Fechas de referencia para la demostración de mora

En el servidor real la mora depende de la fecha actual. Para mostrarla sin manipular datos, hay dos opciones:
- Registrar las ventas con la debida anticipación, para que lleguen vencidas al día de la grabación.
- Mostrar el recorrido automatizado de `test_frontend_cobranza.py`, con reloj fijo y el caso TEA-02, junto con sus capturas.
