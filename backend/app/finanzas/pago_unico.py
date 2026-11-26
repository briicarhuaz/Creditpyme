"""Compra con pago en una sola fecha (Hito 1, 6.3.12 y 7.7 CalcularPagoFechaPactada).

d    = días comerciales (30/360) entre la compra y el vencimiento
TE_d = (1 + TEP) ** (d / D) - 1     (si la tasa es nominal, antes 6.3.4)
M    = Redondear2(P · (1 + TE_d))
I    = M - P
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext

from .errores import DatoFinancieroInvalido
from .fechas import dias_comerciales
from .redondeo import CERO, UNO, a_decimal, contexto_calculo, en_contexto_calculo, redondear_monto
from .tasas import Tasa, tasa_efectiva_dias


@dataclass(frozen=True)
class ResultadoPagoUnico:
    capital: Decimal
    dias_financiamiento: int
    tasa_periodo: Decimal
    interes_compensatorio: Decimal
    monto_vencimiento: Decimal


@en_contexto_calculo
def calcular_pago_fecha_pactada(
    monto_compra: Decimal, tasa: Tasa, fecha_compra: "date | datetime", fecha_vencimiento: date
) -> ResultadoPagoUnico:
    p = redondear_monto(a_decimal(monto_compra, "monto de la compra"))
    if p <= CERO:
        raise DatoFinancieroInvalido("el monto de la compra debe ser mayor que cero")
    d = dias_comerciales(fecha_compra, fecha_vencimiento)
    te = tasa_efectiva_dias(tasa, d)
    with localcontext(contexto_calculo()):
        monto = redondear_monto(p * (UNO + te))
    return ResultadoPagoUnico(p, d, te, monto - p, monto)
