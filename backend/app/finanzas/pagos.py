"""Liquidación e imputación de pagos (Hito 1, 6.3.13, 6.3.14, 4.18 y 7.10).

V  = C + Icomp           (deuda vencida; C = amortización de la cuota o el
                           capital total si es pago único)
TV = V + Imor            (total exigible)

- No se admiten pagos parciales: si el monto entregado es menor que TV, el pago
  se rechaza. Si es mayor, se aplica TV y el excedente se devuelve.
- Orden de imputación: interés moratorio -> interés compensatorio -> capital.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .errores import DatoFinancieroInvalido, PagoRechazado
from .mora import calcular_mora
from .redondeo import CERO, a_decimal, en_contexto_calculo, redondear_monto
from .tasas import Tasa
from .validaciones import credito_tras_pago

ORDEN_IMPUTACION = ("interes_moratorio", "interes_compensatorio", "capital")


@dataclass(frozen=True)
class Obligacion:
    """Obligación exigible: una cuota del cronograma o un pago único."""

    capital: Decimal
    interes_compensatorio: Decimal
    fecha_vencimiento: date

    def __post_init__(self) -> None:
        for campo in ("capital", "interes_compensatorio"):
            valor = redondear_monto(a_decimal(getattr(self, campo), campo))
            if valor < CERO:
                raise DatoFinancieroInvalido(f"{campo} no puede ser negativo")
            object.__setattr__(self, campo, valor)


@dataclass(frozen=True)
class Liquidacion:
    capital: Decimal
    interes_compensatorio: Decimal
    deuda_vencida: Decimal
    dias_mora: int
    interes_moratorio: Decimal
    total_exigible: Decimal


@dataclass(frozen=True)
class Imputacion:
    monto_entregado: Decimal
    a_interes_moratorio: Decimal
    a_interes_compensatorio: Decimal
    a_capital: Decimal
    excedente: Decimal

    @property
    def monto_aplicado(self) -> Decimal:
        return self.a_interes_moratorio + self.a_interes_compensatorio + self.a_capital


@dataclass(frozen=True)
class ResultadoPago:
    liquidacion: Liquidacion
    imputacion: Imputacion
    credito_utilizado: Decimal
    credito_disponible: Decimal


@en_contexto_calculo
def liquidar_obligacion(obligacion: Obligacion, fecha_pago_real: date, tasa_moratoria: Tasa) -> Liquidacion:
    """Calcula V, la mora y el total exigible TV a la fecha de pago real."""
    v = redondear_monto(obligacion.capital + obligacion.interes_compensatorio)
    mora = calcular_mora(v, obligacion.fecha_vencimiento, fecha_pago_real, tasa_moratoria)
    total = redondear_monto(v + mora.interes_moratorio)
    return Liquidacion(
        capital=obligacion.capital,
        interes_compensatorio=obligacion.interes_compensatorio,
        deuda_vencida=v,
        dias_mora=mora.dias_mora,
        interes_moratorio=mora.interes_moratorio,
        total_exigible=total,
    )


@en_contexto_calculo
def imputar_pago(liquidacion: Liquidacion, monto_entregado: Decimal) -> Imputacion:
    """Aplica el pago en el orden mora -> compensatorio -> capital."""
    entregado = a_decimal(monto_entregado, "monto entregado")
    if entregado != redondear_monto(entregado):
        raise DatoFinancieroInvalido("el monto entregado debe tener como máximo dos decimales")
    entregado = redondear_monto(entregado)
    if entregado <= CERO:
        raise DatoFinancieroInvalido("el monto entregado debe ser mayor que cero")
    if entregado < liquidacion.total_exigible:
        raise PagoRechazado(
            f"Pago rechazado: no se permiten pagos parciales "
            f"(exigible {liquidacion.total_exigible}, entregado {entregado})"
        )
    restante = liquidacion.total_exigible
    aplicado: dict[str, Decimal] = {}
    for concepto in ORDEN_IMPUTACION:
        deuda = getattr(liquidacion, concepto)
        parte = min(restante, deuda)
        aplicado[concepto] = parte
        restante -= parte
    return Imputacion(
        monto_entregado=entregado,
        a_interes_moratorio=aplicado["interes_moratorio"],
        a_interes_compensatorio=aplicado["interes_compensatorio"],
        a_capital=aplicado["capital"],
        excedente=redondear_monto(entregado - liquidacion.total_exigible),
    )


@en_contexto_calculo
def registrar_pago(
    obligacion: Obligacion,
    fecha_pago_real: date,
    monto_entregado: Decimal,
    tasa_moratoria: Tasa,
    limite_credito: Decimal,
    credito_utilizado: Decimal,
) -> ResultadoPago:
    """RegistrarPago (7.10), sin persistencia: liquida, imputa y actualiza el crédito."""
    liquidacion = liquidar_obligacion(obligacion, fecha_pago_real, tasa_moratoria)
    imputacion = imputar_pago(liquidacion, monto_entregado)
    utilizado, disponible = credito_tras_pago(limite_credito, credito_utilizado, imputacion.a_capital)
    return ResultadoPago(liquidacion, imputacion, utilizado, disponible)
