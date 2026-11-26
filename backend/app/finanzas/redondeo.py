"""Precisión y redondeo (Hito 1, 4.18 y 6.3.15).

Reglas:
- Los importes monetarios se expresan con dos decimales: Redondear(valor, 2).
- Las tasas conservan como mínimo siete decimales durante el cálculo. Aquí se
  conservan con la precisión completa del contexto (34 dígitos significativos),
  lo que cumple el mínimo; solo se redondean a 7 decimales porcentuales para
  mostrarlas (``tasa_porcentual``).
- No se usa aritmética de punto flotante: ``a_decimal`` rechaza ``float``.

Redondeo monetario: medio hacia arriba (ROUND_HALF_UP), el criterio de
Redondear2 en el pseudocódigo y de las hojas de cálculo usadas para verificar
los casos de prueba.
"""

from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from functools import wraps
from typing import Callable, TypeVar

F = TypeVar("F", bound=Callable)

# Contexto de cálculo: 34 dígitos significativos (equivalente a decimal128).
PRECISION_CALCULO = 34
CENTIMO = Decimal("0.01")
DECIMALES_TASA_PORCENTUAL = 7
CERO = Decimal("0")
UNO = Decimal("1")
CIEN = Decimal("100")


def contexto_calculo() -> Context:
    """Contexto decimal usado en todas las operaciones intermedias."""
    return Context(prec=PRECISION_CALCULO, rounding=ROUND_HALF_UP)


def en_contexto_calculo(funcion: F) -> F:
    """Ejecuta ``funcion`` en el contexto de cálculo, sin depender del contexto del llamador."""

    @wraps(funcion)
    def envoltura(*args, **kwargs):
        with localcontext(contexto_calculo()):
            return funcion(*args, **kwargs)

    return envoltura  # type: ignore[return-value]


def a_decimal(valor: object, nombre: str = "valor") -> Decimal:
    """Convierte ``valor`` a Decimal sin pasar por float.

    Acepta Decimal, int y str. Rechaza float y bool para impedir que un importe
    con error binario (por ejemplo 0.1 + 0.2) entre en el cálculo.
    """
    if isinstance(valor, bool):
        raise TypeError(f"{nombre}: no se admite un valor lógico como número")
    if isinstance(valor, float):
        raise TypeError(
            f"{nombre}: no se admite float en cálculos financieros; use Decimal o str"
        )
    if isinstance(valor, Decimal):
        resultado = valor
    elif isinstance(valor, (int, str)):
        try:
            resultado = Decimal(valor)
        except Exception as exc:  # decimal.InvalidOperation
            raise TypeError(f"{nombre}: {valor!r} no es un número válido") from exc
    else:
        raise TypeError(f"{nombre}: tipo no admitido {type(valor).__name__}")
    if not resultado.is_finite():
        raise TypeError(f"{nombre}: el número debe ser finito")
    return resultado


def redondear_monto(valor: Decimal) -> Decimal:
    """Redondear2: importe monetario a dos decimales, medio hacia arriba."""
    return a_decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP, context=contexto_calculo())


def potencia(base: Decimal, exponente: Decimal) -> Decimal:
    """``base ** exponente`` con exponente real, en el contexto de cálculo.

    Se usa exp(exponente · ln(base)); la base debe ser positiva (1 + tasa).
    """
    if base <= CERO:
        raise ValueError("la base de la potencia debe ser positiva")
    with localcontext(contexto_calculo()):
        if exponente == CERO:
            return UNO
        if exponente == exponente.to_integral_value():
            return base ** int(exponente)
        return (base.ln() * exponente).exp()


def dividir(numerador: Decimal, denominador: Decimal) -> Decimal:
    """División en el contexto de cálculo."""
    with localcontext(contexto_calculo()):
        return numerador / denominador


def tasa_porcentual(tasa_decimal: Decimal) -> Decimal:
    """Expresa una tasa decimal en porcentaje con 7 decimales (solo para mostrar)."""
    with localcontext(contexto_calculo()):
        return (tasa_decimal * CIEN).quantize(
            Decimal(1).scaleb(-DECIMALES_TASA_PORCENTUAL), rounding=ROUND_HALF_UP
        )
