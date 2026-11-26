"""Independencia del contexto Decimal del llamador (auditoría A2)."""

from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, Context, Decimal as D, localcontext

import pytest

from app.finanzas import (
    Obligacion,
    calcular_mora,
    calcular_pago_fecha_pactada,
    generar_cronograma_frances,
    registrar_pago,
    simular_venta_credito,
    validar_credito,
)

from .casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO, TEA_MORA, condicion

CONTEXTOS_HOSTILES = [Context(prec=6, rounding=ROUND_DOWN), Context(prec=9, rounding=ROUND_HALF_EVEN)]


@pytest.mark.parametrize("ctx", CONTEXTOS_HOSTILES, ids=["prec6-down", "prec9-half-even"])
@pytest.mark.parametrize("caso", list(CASOS_CUOTAS))
def test_cronogramas_no_dependen_del_contexto_del_llamador(ctx, caso):
    c = CASOS_CUOTAS[caso]
    with localcontext(ctx):
        r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), c["utilizado"], c["monto"],
                                  "CUOTAS", c["compra"], c["n"])
        filas = [(f.numero, f.saldo_inicial, f.interes, f.amortizacion, f.cuota, f.saldo_final) for f in r.cronograma.filas]
        total = r.cronograma.total_cuotas
    assert r.gracia.capital_capitalizado == c["capital_gracia"]
    assert filas == [(n, D(a), D(b), D(x), D(y), D(z)) for n, a, b, x, y, z in c["filas"]]
    assert total == c["total_cuotas"]


@pytest.mark.parametrize("ctx", CONTEXTOS_HOSTILES, ids=["prec6-down", "prec9-half-even"])
def test_pago_unico_mora_y_pago_no_dependen_del_contexto(ctx):
    c = CASOS_PAGO_UNICO["TEA-02"]
    with localcontext(ctx):
        pu = calcular_pago_fecha_pactada(c["monto"], c["tasa"], c["compra"], c["vencimiento"])
        mora = calcular_mora(pu.monto_vencimiento, c["vencimiento"], c["pago_real"], TEA_MORA)
        pago = registrar_pago(Obligacion(D("1500.00"), D("20.76"), c["vencimiento"]), c["pago_real"],
                              D("1528.33"), TEA_MORA, D("5000.00"), D("2328.00"))
        v = validar_credito(D("5000.00"), D("2500.00"), D("3200.00"))
    assert pu.monto_vencimiento == D("1520.76")
    assert mora.interes_moratorio == D("7.57")
    assert pago.liquidacion.total_exigible == D("1528.33")
    assert v.exceso == D("700.00")
