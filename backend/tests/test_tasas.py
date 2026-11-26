"""Conversión de tasas (6.3.3-6.3.6, 7.2)."""

from decimal import Decimal as D

import pytest

from app.finanzas import (
    DatoFinancieroInvalido,
    Tasa,
    TipoTasa,
    efectiva_a_efectiva,
    nominal_a_efectiva,
    tasa_efectiva_dias,
    tasa_efectiva_mensual,
    tasa_porcentual,
)
from app.finanzas.tasas import numero_capitalizaciones, tasa_por_capitalizacion

from .casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO


@pytest.mark.parametrize("caso", list(CASOS_CUOTAS))
def test_tasa_efectiva_mensual_de_los_casos(caso):
    c = CASOS_CUOTAS[caso]
    assert tasa_porcentual(tasa_efectiva_mensual(c["tasa"])) == c["tem_pct"]


def test_tn03_tasa_periodica_mensual():
    assert tasa_porcentual(tasa_efectiva_mensual(CASOS_PAGO_UNICO["TN-03"]["tasa"])) == D("2.5000000")


def test_numero_de_capitalizaciones_y_tasa_por_periodo():
    # 6.3.3: TNA cap. mensual -> m = 360/30 = 12; cap. trimestral -> m = 4
    assert numero_capitalizaciones("ANUAL", "MENSUAL") == 12
    assert numero_capitalizaciones("ANUAL", "TRIMESTRAL") == 4
    assert tasa_por_capitalizacion(D("0.24"), D(12)) == D("0.02")
    assert tasa_por_capitalizacion(D("0.18"), D(4)) == D("0.045")


def test_nominal_a_efectiva_formula_6_3_4():
    # TN-02: (1 + 0.18/4)^(30/90) - 1 = 1.4780462 %
    te = nominal_a_efectiva(D("0.18"), "ANUAL", "TRIMESTRAL", 30)
    assert tasa_porcentual(te) == D("1.4780462")
    # TNA 24 % cap. mensual a 360 días -> TEA = 1.02^12 - 1
    assert nominal_a_efectiva(D("0.24"), "ANUAL", "MENSUAL", 360) == D("1.02") ** 12 - 1


def test_efectiva_a_efectiva_y_viaje_de_ida_y_vuelta():
    tem = efectiva_a_efectiva(D("0.285"), 360, 30)
    assert tasa_porcentual(tem) == D("2.1116422")
    tea = efectiva_a_efectiva(tem, 30, 360)
    assert abs(tea - D("0.285")) < D("1e-28")


def test_tasa_de_cero_dias_es_cero_y_tasa_cero():
    assert tasa_efectiva_dias(Tasa.efectiva("28.5", "ANUAL"), 0) == 0
    assert tasa_efectiva_dias(Tasa.efectiva("0", "ANUAL"), 30) == 0


def test_conserva_mas_de_siete_decimales_en_el_calculo():
    tem = tasa_efectiva_mensual(Tasa.efectiva("28.5", "ANUAL"))
    assert -tem.as_tuple().exponent > 9  # la tasa no se trunca a 7 decimales porcentuales


def test_validaciones_de_tasa():
    with pytest.raises(DatoFinancieroInvalido):
        Tasa(TipoTasa.NOMINAL, D("24"), "ANUAL")  # nominal sin capitalización
    with pytest.raises(DatoFinancieroInvalido):
        Tasa.efectiva("-1", "ANUAL")
    with pytest.raises(DatoFinancieroInvalido):
        Tasa.efectiva("10", "SEMANAL")
    with pytest.raises(DatoFinancieroInvalido):
        tasa_efectiva_dias(Tasa.efectiva("10", "ANUAL"), -1)
    with pytest.raises(TypeError):
        Tasa.efectiva(28.5, "ANUAL")
    # En una tasa efectiva la capitalización no interviene
    assert Tasa(TipoTasa.EFECTIVA, D("10"), "ANUAL", "MENSUAL").capitalizacion is None
