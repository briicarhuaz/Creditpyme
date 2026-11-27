"""Redondeo del porcentaje almacenado: sin base de datos."""

from decimal import ROUND_DOWN, ROUND_HALF_EVEN, Decimal as D, localcontext

import pytest

from app.servicios.ventas import tasa_aplicada_porcentual


@pytest.mark.parametrize("redondeo_ambiente", [ROUND_HALF_EVEN, ROUND_DOWN])
@pytest.mark.parametrize("tasa, esperado", [
    ("0.012345678905", "1.234567891"),  # empate: HALF_EVEN daría 1.234567890
    ("0.012345678906", "1.234567891"),  # décimo decimal porcentual mayor que 5
    ("0.012345678904", "1.234567890"),
    ("0", "0.000000000"),
])
def test_tasa_aplicada_redondea_medio_hacia_arriba(tasa, esperado, redondeo_ambiente):
    with localcontext() as contexto:
        contexto.rounding = redondeo_ambiente
        resultado = tasa_aplicada_porcentual(D(tasa))
    assert resultado == D(esperado)
    assert resultado.as_tuple().exponent == -9
