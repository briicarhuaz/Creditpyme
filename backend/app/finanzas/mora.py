"""Interés moratorio (Hito 1, 6.3.13 y 7.9 CalcularMora).

dm     = días comerciales (30/360) entre el vencimiento y el pago real
dm <= 0  ->  Imor = 0
TEmor  = tasa moratoria efectiva para dm días (efectiva: 6.3.6; nominal: 6.3.4)
Imor   = Redondear2(V · TEmor),  V = C + Icomp  (monto que debió pagarse)
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from .errores import DatoFinancieroInvalido
from .fechas import dias_comerciales
from .redondeo import CERO, a_decimal, contexto_calculo, en_contexto_calculo, redondear_monto
from .tasas import Tasa, tasa_efectiva_dias


@dataclass(frozen=True)
class ResultadoMora:
    dias_mora: int
    tasa_mora_dias: Decimal
    interes_moratorio: Decimal


@en_contexto_calculo
def calcular_mora(
    deuda_vencida: Decimal, fecha_vencimiento: date, fecha_pago_real: date, tasa_moratoria: Tasa
) -> ResultadoMora:
    v = a_decimal(deuda_vencida, "deuda vencida")
    if v < CERO:
        raise DatoFinancieroInvalido("la deuda vencida no puede ser negativa")
    dm = dias_comerciales(fecha_vencimiento, fecha_pago_real)
    if dm <= 0:
        return ResultadoMora(0, CERO, redondear_monto(CERO))
    te = tasa_efectiva_dias(tasa_moratoria, dm)
    with localcontext(contexto_calculo()):
        interes = redondear_monto(v * te)
    return ResultadoMora(dm, te, interes)
