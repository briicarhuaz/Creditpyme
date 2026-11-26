"""Precisión, redondeo (6.3.15, 4.18) y DiasPeriodo (7.1)."""

from decimal import Decimal as D, localcontext

import pytest

from app.finanzas import DatoFinancieroInvalido, Periodo, a_decimal, dias_periodo, redondear_monto, tasa_porcentual
from app.finanzas.redondeo import contexto_calculo, potencia


@pytest.mark.parametrize(
    "valor, esperado",
    [("2.345", "2.35"), ("2.344999", "2.34"), ("0.005", "0.01"), ("-0.005", "-0.01"), ("519.665", "519.67"), ("10", "10.00")],
)
def test_redondeo_monetario_medio_hacia_arriba(valor, esperado):
    r = redondear_monto(D(valor))
    assert r == D(esperado)
    assert r.as_tuple().exponent == -2  # siempre dos decimales


def test_rechaza_float_en_calculos():
    with pytest.raises(TypeError):
        a_decimal(0.1)
    with pytest.raises(TypeError):
        redondear_monto(519.67)
    with pytest.raises(TypeError):
        a_decimal(True)
    with pytest.raises(TypeError):
        a_decimal(D("NaN"))


def test_tasa_porcentual_con_siete_decimales():
    assert tasa_porcentual(D("0.0211164220123")) == D("2.1116422")
    assert tasa_porcentual(D("0.0211164220123")).as_tuple().exponent == -7


def test_potencia_exponente_real_y_entero():
    assert potencia(D("1.02"), D(2)) == D("1.0404")
    assert potencia(D("1.02"), D(0)) == D(1)
    # ((1.285)^(1/12))^12 = 1.285 con el contexto de 34 dígitos
    with localcontext(contexto_calculo()):
        tem = potencia(D("1.285"), D(1) / D(12))
        assert abs(tem ** 12 - D("1.285")) < D("1e-30")


@pytest.mark.parametrize(
    "periodo, dias",
    [("DIARIO", 1), ("QUINCENAL", 15), ("MENSUAL", 30), ("BIMESTRAL", 60), ("TRIMESTRAL", 90),
     ("CUATRIMESTRAL", 120), ("SEMESTRAL", 180), ("ANUAL", 360), ("anual", 360), (Periodo.MENSUAL, 30)],
)
def test_dias_periodo(periodo, dias):
    assert dias_periodo(periodo) == dias


def test_dias_periodo_desconocido():
    with pytest.raises(DatoFinancieroInvalido):
        dias_periodo("SEMANAL")
