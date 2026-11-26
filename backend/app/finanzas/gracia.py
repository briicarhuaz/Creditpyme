"""Período de gracia total con capitalización única (Hito 1, 6.3.7 y 7.4).

g   = días comerciales (30/360) entre la compra y la fecha de pago del ciclo
      asignado; no se ingresa manualmente.
TEg = (1 + TEP) ** (g / D) - 1
P'  = Redondear2(P · (1 + TEg))

La gracia se capitaliza una sola vez y cubre hasta la fecha de pago del ciclo;
la primera cuota vence un mes después (7.6), de modo que ningún día se cobra
dos veces. El cronograma recibe P' ya capitalizado y no vuelve a capitalizar.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext

from .errores import DatoFinancieroInvalido
from .fechas import dias_comerciales
from .redondeo import CERO, UNO, a_decimal, contexto_calculo, en_contexto_calculo, redondear_monto
from .tasas import Tasa, tasa_efectiva_dias


@dataclass(frozen=True)
class ResultadoGracia:
    capital_inicial: Decimal
    dias_gracia: int
    tasa_gracia: Decimal
    capital_capitalizado: Decimal

    @property
    def interes_capitalizado(self) -> Decimal:
        return self.capital_capitalizado - self.capital_inicial


@en_contexto_calculo
def capitalizar_gracia(
    capital: Decimal, tasa: Tasa, fecha_compra: "date | datetime", fecha_pago_ciclo: date
) -> ResultadoGracia:
    """CapitalizarGracia (7.4)."""
    p = a_decimal(capital, "capital")
    if p <= CERO:
        raise DatoFinancieroInvalido("el capital debe ser mayor que cero")
    g = dias_comerciales(fecha_compra, fecha_pago_ciclo)
    if g <= 0:
        return ResultadoGracia(redondear_monto(p), 0, CERO, redondear_monto(p))
    teg = tasa_efectiva_dias(tasa, g)
    with localcontext(contexto_calculo()):
        capitalizado = redondear_monto(p * (UNO + teg))
    return ResultadoGracia(redondear_monto(p), g, teg, capitalizado)
