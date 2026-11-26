"""Convención 30/360, ciclos de corte y pago (6.3.7, 7.8; Tablas 20 y 21)."""

from datetime import date, datetime, time

import pytest

from app.finanzas import DatoFinancieroInvalido, determinar_ciclo, dias_comerciales, fecha_valida, sumar_meses

from .casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO, CORTE_30_PAGO_5, DIAS_30_360, FECHAS_LIMITE


@pytest.mark.parametrize("inicio, fin, dias", DIAS_30_360)
def test_tabla_20_convencion_30_360(inicio, fin, dias):
    assert dias_comerciales(inicio, fin) == dias


@pytest.mark.parametrize(
    "inicio, fin, dias",
    [
        (date(2026, 10, 5), date(2026, 10, 15), 10),   # mora TEA-02 / TN-03
        (date(2026, 9, 12), date(2026, 10, 5), 23),    # financiamiento TEA-02 / TN-03
        (date(2026, 9, 10), date(2026, 10, 5), 25),    # gracia TN-01
        (date(2026, 9, 15), date(2026, 10, 5), 20),    # gracia TN-02
        (date(2026, 10, 30), date(2026, 10, 31), 0),   # inicial 30 y final 31 -> final 30
        (date(2026, 10, 15), date(2026, 10, 31), 16),  # final 31 con inicial < 30 se mantiene
        (date(2028, 2, 29), date(2028, 3, 1), 1),      # fin de febrero bisiesto -> día 30
        (date(2027, 1, 30), date(2027, 2, 28), 30),    # final fin de febrero -> día 30
        (date(2026, 12, 15), date(2027, 1, 15), 30),   # cambio de año
        (date(2026, 10, 15), date(2026, 10, 5), 0),    # negativo -> 0
    ],
)
def test_30_360_casos_adicionales(inicio, fin, dias):
    assert dias_comerciales(inicio, fin) == dias


def test_30_360_acepta_fecha_y_hora():
    assert dias_comerciales(datetime(2026, 10, 31, 10, 0), date(2026, 12, 5)) == 35


@pytest.mark.parametrize("caso, dia_corte, hora_corte, dia_pago, compra, vencimiento, siguiente", FECHAS_LIMITE)
def test_tabla_21_fechas_limite(caso, dia_corte, hora_corte, dia_pago, compra, vencimiento, siguiente):
    ciclo = determinar_ciclo(compra, dia_corte, hora_corte, dia_pago)
    assert ciclo.fecha_pago == vencimiento, caso
    assert ciclo.ciclo_siguiente is siguiente, caso


def test_cortes_asignados_de_la_tabla_21():
    # FL-3: abril no tiene día 31 -> corte 30/04/2027 23:59
    assert determinar_ciclo(datetime(2027, 4, 15, 10), 31, time(23, 59), 10).fecha_hora_corte == datetime(2027, 4, 30, 23, 59)
    # FL-6: febrero no tiene día 30 -> corte 28/02/2027 23:59
    assert determinar_ciclo(datetime(2027, 2, 15, 12), 30, time(23, 59), 5).fecha_hora_corte == datetime(2027, 2, 28, 23, 59)
    # FL-2: la compra cae en el ciclo siguiente, cuyo corte es el 20/10/2026 18:00
    assert determinar_ciclo(datetime(2026, 9, 20, 18, 1), 20, time(18, 0), 26).fecha_hora_corte == datetime(2026, 10, 20, 18, 0)


def test_tea05_compra_posterior_a_la_hora_de_corte():
    ciclo = determinar_ciclo(datetime(2026, 10, 31, 10, 0), **CORTE_30_PAGO_5)
    assert ciclo.ciclo_siguiente
    assert ciclo.fecha_hora_corte == datetime(2026, 11, 30, 23, 59)
    assert ciclo.fecha_pago == date(2026, 12, 5)


def test_tea03_compra_del_ciclo_de_octubre():
    ciclo = determinar_ciclo(datetime(2026, 10, 2, 9, 30), **CORTE_30_PAGO_5)
    assert not ciclo.ciclo_siguiente
    assert ciclo.fecha_hora_corte == datetime(2026, 10, 30, 23, 59)
    assert ciclo.fecha_pago == date(2026, 11, 5)


@pytest.mark.parametrize("caso", list(CASOS_CUOTAS) + list(CASOS_PAGO_UNICO))
def test_fecha_de_pago_del_ciclo_de_cada_caso(caso):
    c = CASOS_CUOTAS.get(caso) or CASOS_PAGO_UNICO[caso]
    esperado = c.get("pago_ciclo") or c.get("vencimiento")
    assert determinar_ciclo(c["compra"], **CORTE_30_PAGO_5).fecha_pago == esperado


@pytest.mark.parametrize(
    "compra, siguiente",
    [
        (datetime(2026, 9, 20, 17, 59, 59, 999999), False),  # instante anterior
        (datetime(2026, 9, 20, 18, 0, 0), False),            # igualdad: ciclo actual (<=)
        (datetime(2026, 9, 20, 18, 0, 0, 1), True),          # primer instante posterior
        (datetime(2026, 9, 20, 18, 0, 59), True),            # dentro del minuto, pero posterior
    ],
)
def test_comparacion_literal_con_el_instante_de_corte(compra, siguiente):
    """7.8: fechaHoraCompra <= fechaCorteCiclo, comparando el instante completo."""
    ciclo = determinar_ciclo(compra, 20, time(18, 0), 26)
    assert ciclo.ciclo_siguiente is siguiente
    assert ciclo.fecha_pago == (date(2026, 10, 26) if siguiente else date(2026, 9, 26))


def test_rechaza_fechas_con_zona_horaria():
    from datetime import timezone
    with pytest.raises(DatoFinancieroInvalido):
        determinar_ciclo(datetime(2026, 9, 20, 18, 0, tzinfo=timezone.utc), 20, time(18, 0), 26)


def test_cambio_de_anio_en_el_ciclo():
    ciclo = determinar_ciclo(datetime(2026, 12, 31, 8, 0), 30, time(23, 59), 5)
    assert ciclo.ciclo_siguiente
    assert ciclo.fecha_hora_corte == datetime(2027, 1, 30, 23, 59)
    assert ciclo.fecha_pago == date(2027, 2, 5)


def test_fecha_valida_normaliza_mes_y_dia():
    assert fecha_valida(2026, 13, 5) == date(2027, 1, 5)
    assert fecha_valida(2027, 2, 31) == date(2027, 2, 28)
    assert fecha_valida(2028, 2, 30) == date(2028, 2, 29)
    assert fecha_valida(2027, 4, 31) == date(2027, 4, 30)
    with pytest.raises(DatoFinancieroInvalido):
        fecha_valida(2027, 4, 32)


def test_sumar_meses_no_desplaza_el_dia_configurado():
    base = date(2027, 1, 31)
    assert [sumar_meses(base, k, 31) for k in range(1, 4)] == [date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30)]
    assert sumar_meses(date(2027, 12, 5), 1, 5) == date(2028, 1, 5)


def test_dias_de_corte_y_pago_invalidos():
    with pytest.raises(DatoFinancieroInvalido):
        determinar_ciclo(datetime(2026, 9, 1), 0, time(23, 59), 5)
    with pytest.raises(DatoFinancieroInvalido):
        determinar_ciclo(datetime(2026, 9, 1), 30, time(23, 59), 32)
    with pytest.raises(DatoFinancieroInvalido):
        determinar_ciclo(date(2026, 9, 1), 30, time(23, 59), 5)
