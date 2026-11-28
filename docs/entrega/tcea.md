# TCEA de las operaciones de CreditPyme: procedimiento y origen de la diferencia

## Definición

La Res. SBS 8181-2012 (Reglamento de Transparencia) define la **TCEA** como la tasa que iguala el valor actual de todas las cuotas y pagos con el monto efectivamente recibido en préstamo. Incluye el interés y todos los cargos: comisiones, gastos y seguros.

CreditPyme no cobra comisiones, gastos ni seguros, y capitaliza la gracia a la misma tasa. **En teoría, la TCEA es igual a la TEA pactada.** El procedimiento siguiente lo comprueba y explica la diferencia observada.

## Procedimiento (base 360, meses de 30 días)

1. Flujos del cliente: recibe *P* en la fecha de compra (−P en t = 0) y paga las cuotas o el pago único en sus vencimientos.
2. Plazo de cada flujo en días comerciales (30/360) desde la compra.
3. TIR por período: la tasa *r* que hace VAN = 0, obtenida por bisección con 50 dígitos de precisión.
4. Anualización: TCEA = (1 + r)^(360/días del período) − 1.
5. Para aislar el efecto de cada redondeo se repite el cálculo agregando los redondeos uno por uno.

El cálculo es documental: no forma parte del sistema y no modifica el motor financiero. Se ejecutó con los datos del caso del Hito 1 (`backend/tests/casos_hito1.py`).

## Caso TEA-01: cuotas

Datos: compra 05/09/2026, P = 2 840.00, TEA 28.5 %, gracia total de 30 días capitalizada y 6 cuotas mensuales desde el 05/11/2026.

| Escenario | Capital tras gracia | Cuotas | TCEA |
|---|---:|---|---:|
| A. Sin redondeos (TEM exacta 2.11164217…%) | 2 899.970638 | 6 × 519.6719 | **28.500000 %** |
| B. + TEM con 9 decimales (0.021116422), como el motor | 2 899.970638 | 6 × 519.6719 | 28.500000 % |
| C. + capital tras gracia redondeado a 2 decimales | 2 899.97 | 6 × 519.6718 | 28.499924 % |
| D. + cuota a 2 decimales y ajuste de la última cuota (sistema real) | 2 899.97 | 5 × 519.67 + 519.69 | **28.500839 %** |

**Origen de la diferencia (+0.0008 puntos):**
- Redondear la cuota a 519.67 hace que el cliente pague 0.0018 menos en cada una de las cinco primeras cuotas.
- La última cuota (519.69) cancela el saldo acumulado, incluido el interés de esas diferencias. Pagar un poco menos al inicio y algo más al final, con intereses también redondeados a 2 decimales en cada período, eleva la TIR en 0.0008 puntos.
- El efecto del redondeo del capital (−0.0001 puntos) es menor y de signo contrario.
- La precisión de la TEM con 9 decimales no influye en los seis primeros decimales de la TCEA.
- En dinero, el cliente paga 3 118.04 frente a 3 118.03 sin redondeos: un céntimo más.

## Caso TEA-02: pago único

Datos: P = 1 500.00, TEA 24 %, 23 días.

| Escenario | Total al vencimiento | TCEA |
|---|---:|---:|
| Sin redondeo | 1 520.757149 | **24.000000 %** |
| Con el monto redondeado a 2 decimales (sistema real) | 1 520.76 | **24.003639 %** |

El interés de 20.757149 se redondea a 20.76 (+0.0029). Al anualizar un plazo de solo 23 días, esa diferencia se amplifica a +0.0036 puntos.

## Conclusión

- La diferencia entre la TEA pactada y la TIR de los flujos **se debe exclusivamente al redondeo monetario a 2 decimales** que exige el Anexo A del enunciado: cuota, interés y ajuste de la última cuota. No proviene de un error de flujos, fechas ni tasas.
- Sin redondeos, la TCEA es exactamente igual a la TEA.
- Por eso **no se agrega un indicador TCEA al sistema**: informaría la misma tasa pactada con diferencias de céntimos, sin aportar información.
- El informe debe presentar esta equivalencia y la tabla anterior como evidencia del costo efectivo del instrumento (rúbrica ABET 1).
