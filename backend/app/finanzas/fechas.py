"""Fechas comerciales, ciclos de corte y fechas de pago (Hito 1, 6.3.7 y 7.8).

- ``dias_comerciales``: CalcularDiasComerciales, convención 30/360 del 6.3.7.
- ``fecha_valida``: FechaValida; un día inexistente en el mes se fija en el
  último día del mes (día 31 en abril -> 30/04; día 30 en febrero -> 28/02 o
  29/02 en bisiesto). Solo construye fechas reales del calendario.
- ``determinar_ciclo``: DeterminarFechaPago; asigna el ciclo de la compra.
- ``sumar_meses``: vencimientos sucesivos construidos siempre desde el día
  configurado, para que el día no se desplace al pasar por meses cortos.
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, time

from .errores import DatoFinancieroInvalido


def dias_del_mes(anio: int, mes: int) -> int:
    """DiasDelMes, con la regla gregoriana de bisiestos."""
    return monthrange(anio, mes)[1]


def es_fin_de_febrero(fecha: date) -> bool:
    return fecha.month == 2 and fecha.day == dias_del_mes(fecha.year, 2)


def _validar_dia(dia: int, nombre: str) -> None:
    if isinstance(dia, bool) or not isinstance(dia, int) or not 1 <= dia <= 31:
        raise DatoFinancieroInvalido(f"{nombre} debe ser un entero entre 1 y 31")


def fecha_valida(anio: int, mes: int, dia: int) -> date:
    """FechaValida: normaliza el mes (> 12 pasa al año siguiente) y el día."""
    _validar_dia(dia, "el día")
    if mes < 1:
        raise DatoFinancieroInvalido("el mes debe ser positivo")
    anio += (mes - 1) // 12
    mes = (mes - 1) % 12 + 1
    return date(anio, mes, min(dia, dias_del_mes(anio, mes)))


def dias_comerciales(fecha_inicio: date, fecha_fin: date) -> int:
    """CalcularDiasComerciales (convención 30/360 del Hito 1, 6.3.7 y 7.8).

    - Si el día inicial es 31 o es el último día de febrero, se toma 30.
    - Si el día final es el último día de febrero, se toma 30.
    - Si el día final es 31 y el inicial (ya ajustado) es 30 o 31, se toma 30.
    - Un resultado negativo se lleva a 0.
    """
    if isinstance(fecha_inicio, datetime):
        fecha_inicio = fecha_inicio.date()
    if isinstance(fecha_fin, datetime):
        fecha_fin = fecha_fin.date()
    d1 = fecha_inicio.day
    d2 = fecha_fin.day
    if d1 == 31 or es_fin_de_febrero(fecha_inicio):
        d1 = 30
    if es_fin_de_febrero(fecha_fin):
        d2 = 30
    if d2 == 31 and d1 >= 30:
        d2 = 30
    dias = (
        (fecha_fin.year - fecha_inicio.year) * 360
        + (fecha_fin.month - fecha_inicio.month) * 30
        + (d2 - d1)
    )
    return max(dias, 0)


@dataclass(frozen=True)
class CicloAsignado:
    """Ciclo al que se asigna una compra."""

    fecha_hora_corte: datetime
    """Corte del ciclo asignado (el que incluye la compra)."""
    fecha_pago: date
    """Fecha de pago del ciclo asignado (FechaPagoCicloAsignado)."""
    ciclo_siguiente: bool
    """True si la compra fue posterior al corte de su mes."""


def fecha_hora_corte(anio: int, mes: int, dia_corte: int, hora_corte: time) -> datetime:
    """FechaHoraValida: corte de un mes con el día normalizado y la hora de corte."""
    return datetime.combine(fecha_valida(anio, mes, dia_corte), hora_corte)


def _desfase_pago(dia_corte: int, dia_pago: int) -> int:
    """0 si el pago del ciclo cae en el mismo mes del corte; 1 si en el siguiente."""
    return 0 if dia_pago > dia_corte else 1


def determinar_ciclo(
    fecha_hora_compra: datetime, dia_corte: int, hora_corte: time, dia_pago: int
) -> CicloAsignado:
    """DeterminarFechaPago (7.8).

    La compra pertenece al ciclo del mes si ``fecha_hora_compra <= corte``; una
    compra exactamente a la hora de corte es del ciclo actual y una un minuto
    después, del siguiente. Se compara el instante completo, tal como el
    pseudocódigo: con corte 18:00, una compra a las 18:00:01 ya es del ciclo
    siguiente. (Si el negocio quisiera que todo el minuto de corte fuera
    inclusivo, debe establecerlo el equipo; no está en el Hito 1.)
    """
    _validar_dia(dia_corte, "el día de corte")
    _validar_dia(dia_pago, "el día de pago")
    if not isinstance(fecha_hora_compra, datetime):
        raise DatoFinancieroInvalido("la compra requiere fecha y hora")
    if fecha_hora_compra.tzinfo is not None or hora_corte.tzinfo is not None:
        raise DatoFinancieroInvalido("las fechas y horas deben ser locales del negocio, sin zona horaria")
    compra = fecha_hora_compra
    corte_hora = hora_corte

    anio, mes = compra.year, compra.month
    corte_mes = fecha_hora_corte(anio, mes, dia_corte, corte_hora)
    desfase = _desfase_pago(dia_corte, dia_pago)
    siguiente = compra > corte_mes
    salto = 1 if siguiente else 0
    return CicloAsignado(
        fecha_hora_corte=fecha_hora_corte(anio, mes + salto, dia_corte, corte_hora),
        fecha_pago=fecha_valida(anio, mes + desfase + salto, dia_pago),
        ciclo_siguiente=siguiente,
    )


def sumar_meses(fecha_base: date, meses: int, dia_pago: int) -> date:
    """SumarMeses: vencimiento ``meses`` después de ``fecha_base``.

    Se construye a partir del día de pago configurado, no de la fecha ya
    ajustada (p. ej. día 31: 31/01 -> 28/02 -> 31/03).
    """
    if meses < 0:
        raise DatoFinancieroInvalido("el número de meses no puede ser negativo")
    return fecha_valida(fecha_base.year, fecha_base.month + meses, dia_pago)
