"""Conversión de períodos a días comerciales (Hito 1, algoritmo 7.1 DiasPeriodo).

Año comercial de 360 días y meses de 30 días (4.18).
"""

from enum import Enum

from .errores import DatoFinancieroInvalido


class Periodo(str, Enum):
    DIARIO = "DIARIO"
    QUINCENAL = "QUINCENAL"
    MENSUAL = "MENSUAL"
    BIMESTRAL = "BIMESTRAL"
    TRIMESTRAL = "TRIMESTRAL"
    CUATRIMESTRAL = "CUATRIMESTRAL"
    SEMESTRAL = "SEMESTRAL"
    ANUAL = "ANUAL"


DIAS_POR_PERIODO: dict[Periodo, int] = {
    Periodo.DIARIO: 1,
    Periodo.QUINCENAL: 15,
    Periodo.MENSUAL: 30,
    Periodo.BIMESTRAL: 60,
    Periodo.TRIMESTRAL: 90,
    Periodo.CUATRIMESTRAL: 120,
    Periodo.SEMESTRAL: 180,
    Periodo.ANUAL: 360,
}

DIAS_MES_COMERCIAL = DIAS_POR_PERIODO[Periodo.MENSUAL]


def a_periodo(valor: "Periodo | str") -> Periodo:
    """Normaliza un período escrito como texto ("anual", "MENSUAL"...)."""
    if isinstance(valor, Periodo):
        return valor
    try:
        return Periodo(str(valor).strip().upper())
    except ValueError as exc:
        raise DatoFinancieroInvalido(f"período no reconocido: {valor!r}") from exc


def dias_periodo(periodo: "Periodo | str") -> int:
    """DiasPeriodo: días comerciales de un período.

    En el pseudocódigo un período desconocido devuelve -1; aquí se lanza
    DatoFinancieroInvalido.
    """
    return DIAS_POR_PERIODO[a_periodo(periodo)]
