"""Pago único (6.3.12, 7.7), mora (6.3.13, 7.9) y registro de pago con prelación (6.3.14, 7.10)."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.finanzas import (
    ORDEN_IMPUTACION,
    DatoFinancieroInvalido,
    Obligacion,
    PagoRechazado,
    calcular_mora,
    calcular_pago_fecha_pactada,
    imputar_pago,
    liquidar_obligacion,
    redondear_monto,
    registrar_pago,
    tasa_porcentual,
)
from app.finanzas.tasas import tasa_efectiva_dias

from .casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO, TEA_MORA

UNICOS = list(CASOS_PAGO_UNICO)


@pytest.mark.parametrize("caso", UNICOS)
def test_pago_unico_monto_al_vencimiento(caso):
    c = CASOS_PAGO_UNICO[caso]
    r = calcular_pago_fecha_pactada(c["monto"], c["tasa"], c["compra"], c["vencimiento"])
    assert r.dias_financiamiento == c["dias"]
    assert r.monto_vencimiento == redondear_monto(c["monto"] * (1 + r.tasa_periodo))  # paso intermedio
    assert r.interes_compensatorio == c["interes"]
    assert r.monto_vencimiento == c["monto_vencimiento"]
    assert r.interes_compensatorio == r.monto_vencimiento - r.capital


def test_tea02_monto_al_vencimiento_obligatorio():
    c = CASOS_PAGO_UNICO["TEA-02"]
    r = calcular_pago_fecha_pactada(c["monto"], c["tasa"], c["compra"], c["vencimiento"])
    assert r.monto_vencimiento == D("1520.76")
    # TEA 24 % a 23 días: (1.24)^(23/360) - 1
    assert r.tasa_periodo == tasa_efectiva_dias(c["tasa"], 23)
    assert r.tasa_periodo.quantize(D("1e-9")) == D("0.013838099")  # intermedio recalculado


@pytest.mark.parametrize("caso", UNICOS)
def test_mora_de_los_casos_de_referencia(caso):
    c = CASOS_PAGO_UNICO[caso]
    m = calcular_mora(c["monto_vencimiento"], c["vencimiento"], c["pago_real"], c["mora"])
    assert m.dias_mora == c["dias_mora"]
    assert m.interes_moratorio == redondear_monto(c["monto_vencimiento"] * m.tasa_mora_dias)
    assert m.interes_moratorio == c["mora_esperada"]


def test_mora_tea02_obligatoria_paso_a_paso():
    # 1.5 % mensual efectiva a 10 días: (1.015)^(10/30) - 1; Imor = Redondear2(1520.76 · TE)
    m = calcular_mora(D("1520.76"), date(2026, 10, 5), date(2026, 10, 15), TEA_MORA)
    assert m.dias_mora == 10
    assert tasa_porcentual(m.tasa_mora_dias) == D("0.4975206")  # intermedio recalculado
    assert D("7.565") < D("1520.76") * m.tasa_mora_dias < D("7.575")
    assert m.interes_moratorio == D("7.57")


@pytest.mark.parametrize("pago_real", [date(2026, 10, 5), date(2026, 10, 1)])
def test_sin_atraso_no_hay_mora(pago_real):
    m = calcular_mora(D("1520.76"), date(2026, 10, 5), pago_real, TEA_MORA)
    assert m.dias_mora == 0 and m.interes_moratorio == D("0.00")


@pytest.mark.parametrize("caso", UNICOS)
def test_registro_de_pago_con_mora_y_prelacion(caso):
    c = CASOS_PAGO_UNICO[caso]
    obligacion = Obligacion(c["monto"], c["interes"], c["vencimiento"])
    limite = D(c["limite"])
    utilizado = c["utilizado"] + c["monto"]  # tras la venta
    r = registrar_pago(obligacion, c["pago_real"], c["total"], c["mora"], limite, utilizado)
    liq = r.liquidacion
    assert liq.deuda_vencida == c["monto_vencimiento"]          # V = C + Icomp
    assert liq.interes_moratorio == c["mora_esperada"]
    assert liq.total_exigible == c["total"]                     # TV = V + Imor
    imp = r.imputacion
    assert (imp.a_interes_moratorio, imp.a_interes_compensatorio, imp.a_capital) == (
        c["mora_esperada"], c["interes"], c["monto"]
    )
    assert imp.excedente == D("0.00")
    assert r.credito_utilizado == c["utilizado"]                # vuelve al nivel anterior a la venta
    assert r.credito_disponible == limite - c["utilizado"]


def test_tea02_total_y_desglose_tabla_23():
    c = CASOS_PAGO_UNICO["TEA-02"]
    liq = liquidar_obligacion(Obligacion(D("1500.00"), D("20.76"), c["vencimiento"]), c["pago_real"], TEA_MORA)
    imp = imputar_pago(liq, D("1528.33"))
    assert liq.total_exigible == D("1528.33")
    assert (imp.a_interes_moratorio, imp.a_interes_compensatorio, imp.a_capital) == (D("7.57"), D("20.76"), D("1500.00"))


def test_orden_de_imputacion():
    assert ORDEN_IMPUTACION == ("interes_moratorio", "interes_compensatorio", "capital")


def test_pago_parcial_rechazado():
    c = CASOS_PAGO_UNICO["TEA-02"]
    liq = liquidar_obligacion(Obligacion(D("1500.00"), D("20.76"), c["vencimiento"]), c["pago_real"], TEA_MORA)
    with pytest.raises(PagoRechazado):
        imputar_pago(liq, D("1528.32"))
    # Pagar solo el monto sin mora tampoco basta cuando hay atraso
    with pytest.raises(PagoRechazado):
        imputar_pago(liq, D("1520.76"))


def test_excedente_se_devuelve():
    c = CASOS_PAGO_UNICO["TEA-02"]
    liq = liquidar_obligacion(Obligacion(D("1500.00"), D("20.76"), c["vencimiento"]), c["pago_real"], TEA_MORA)
    imp = imputar_pago(liq, D("1600.00"))
    assert imp.monto_aplicado == D("1528.33")
    assert imp.excedente == D("71.67")


def test_monto_entregado_invalido():
    liq = liquidar_obligacion(Obligacion(D("10.00"), D("1.00"), date(2026, 10, 5)), date(2026, 10, 5), TEA_MORA)
    with pytest.raises(DatoFinancieroInvalido):
        imputar_pago(liq, D("11.001"))
    with pytest.raises(TypeError):
        imputar_pago(liq, 11.0)


def test_pago_puntual_de_la_cuota_1_de_tea01():
    """Tabla 23 (7.12): cuota 1 de TEA-01 = 519.67 (capital 458.43 + interés 61.24), sin mora."""
    c = CASOS_CUOTAS["TEA-01"]
    r = registrar_pago(
        Obligacion(D("458.43"), D("61.24"), date(2026, 11, 5)), date(2026, 11, 5), D("519.67"),
        c["mora"], D(c["limite"]), D("2899.97"),
    )
    assert r.liquidacion.total_exigible == D("519.67")
    assert r.liquidacion.interes_moratorio == D("0.00")
    assert r.credito_utilizado == D("2441.54")  # baja por la amortización: saldo final de la cuota 1


def test_mora_de_una_cuota_atrasada_se_calcula_sobre_la_cuota_completa():
    m = liquidar_obligacion(Obligacion(D("458.43"), D("61.24"), date(2026, 11, 5)), date(2026, 11, 15), TEA_MORA)
    assert m.deuda_vencida == D("519.67")
    assert m.interes_moratorio == redondear_monto(D("519.67") * tasa_efectiva_dias(TEA_MORA, 10))
