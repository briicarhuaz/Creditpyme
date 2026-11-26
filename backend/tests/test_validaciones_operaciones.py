"""Validaciones del crédito (6.3.2, 7.3) y venta completa (6.3.1, 7.11), incluida la capitalización única."""

from datetime import date, datetime, time
from decimal import Decimal as D
from unittest import mock

import pytest

from app.finanzas import (
    CondicionCredito,
    DatoFinancieroInvalido,
    ItemVenta,
    Modalidad,
    OperacionRechazada,
    Tasa,
    calcular_monto_venta,
    dias_comerciales,
    simular_venta_credito,
    validar_credito,
    validar_numero_cuotas,
)
from app.finanzas import operaciones
from app.finanzas.validaciones import credito_tras_pago, credito_tras_venta, validar_modalidad_productos

from .casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO, CASOS_RECHAZO_LIMITE, TEA_MORA, condicion


# ---------- 7.3 ValidarCredito ----------

@pytest.mark.parametrize("caso", list(CASOS_RECHAZO_LIMITE))
def test_rechazo_por_limite(caso):
    monto, limite, utilizado, disponible, exceso = CASOS_RECHAZO_LIMITE[caso]
    v = validar_credito(D(limite), utilizado, monto)
    assert not v.aprobada
    assert v.credito_disponible == disponible
    assert v.exceso == exceso


def test_compra_igual_al_disponible_se_aprueba():
    v = validar_credito(D("5000.00"), D("2500.00"), D("2500.00"))
    assert v.aprobada and v.exceso == D("0.00")


def test_un_centimo_sobre_el_disponible_se_rechaza():
    v = validar_credito(D("5000.00"), D("2500.00"), D("2500.01"))
    assert not v.aprobada and v.exceso == D("0.01")


@pytest.mark.parametrize("caso", list(CASOS_CUOTAS) + list(CASOS_PAGO_UNICO))
def test_disponible_antes_de_compra_de_los_casos(caso):
    c = CASOS_CUOTAS.get(caso) or CASOS_PAGO_UNICO[caso]
    assert validar_credito(D(c["limite"]), c["utilizado"], c["monto"]).aprobada


def test_validaciones_de_montos():
    with pytest.raises(DatoFinancieroInvalido):
        validar_credito(D("5000.00"), D("0.00"), D("0.00"))
    with pytest.raises(DatoFinancieroInvalido):
        validar_credito(D("5000.00"), D("-1.00"), D("10.00"))
    with pytest.raises(DatoFinancieroInvalido):
        validar_credito(D("5000.00"), D("0.00"), D("10.005"))
    with pytest.raises(TypeError):
        validar_credito(5000.0, D("0.00"), D("10.00"))


def test_numero_de_cuotas_y_plazo_maximo():
    assert validar_numero_cuotas(6, 6) == 6
    with pytest.raises(OperacionRechazada):
        validar_numero_cuotas(0, 6)
    with pytest.raises(OperacionRechazada):
        validar_numero_cuotas(7, 6)
    with pytest.raises(DatoFinancieroInvalido):
        validar_numero_cuotas("6", 6)


def test_condicion_de_credito_segun_ddl():
    t = Tasa.efectiva("28.5", "ANUAL")
    base = dict(limite_credito=D("1000.00"), plazo_maximo_meses=12, tasa_compensatoria=t, tasa_moratoria=TEA_MORA,
                dia_corte=30, dia_pago=5)
    assert CondicionCredito(**base).hora_corte == time(23, 59)
    for cambio in [dict(limite_credito=D("0")), dict(plazo_maximo_meses=37), dict(plazo_maximo_meses=0),
                   dict(dia_corte=0), dict(dia_pago=32), dict(moneda="EUR"), dict(limite_credito=D("10.001"))]:
        with pytest.raises(DatoFinancieroInvalido):
            CondicionCredito(**{**base, **cambio})


def test_modalidad_permitida_por_productos():
    assert validar_modalidad_productos(Modalidad.CUOTAS, ["AMBAS", "CUOTAS"])
    assert not validar_modalidad_productos(Modalidad.CUOTAS, ["AMBAS", "UNICO"])
    assert validar_modalidad_productos(Modalidad.UNICO, ["UNICO", "AMBAS"])


def test_credito_utilizado_tras_venta_y_pago():
    assert credito_tras_venta(D("6500.00"), D("0.00"), D("2899.97")) == (D("2899.97"), D("3600.03"))
    assert credito_tras_pago(D("6500.00"), D("2899.97"), D("458.43")) == (D("2441.54"), D("4058.46"))
    assert credito_tras_pago(D("6500.00"), D("10.00"), D("20.00")) == (D("0.00"), D("6500.00"))


# ---------- 6.3.1 monto de la venta ----------

def test_monto_de_la_venta_con_precio_de_credito():
    items = [ItemVenta(D("2"), D("1250.00")), ItemVenta(D("3"), D("113.33")), ItemVenta(D("0.5"), D("0.01"))]
    assert calcular_monto_venta(items) == D("2840.00")  # 2500.00 + 339.99 + 0.01
    with pytest.raises(DatoFinancieroInvalido):
        calcular_monto_venta([])
    with pytest.raises(DatoFinancieroInvalido):
        ItemVenta(D("0"), D("10.00"))


# ---------- 7.11 venta completa ----------

@pytest.mark.parametrize("caso", list(CASOS_CUOTAS))
def test_venta_en_cuotas_de_extremo_a_extremo(caso):
    c = CASOS_CUOTAS[caso]
    r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), c["utilizado"], c["monto"],
                              "CUOTAS", c["compra"], c["n"])
    assert r.aprobada, r.motivo
    assert r.ciclo.fecha_pago == c["pago_ciclo"]
    assert r.gracia.dias_gracia == c["dias_gracia"]
    assert r.gracia.capital_capitalizado == c["capital_gracia"]
    assert r.cronograma.cuota_base == c["cuota"]
    assert r.cronograma.filas[0].fecha_vencimiento == c["primer_vencimiento"]
    assert r.cronograma.filas[-1].saldo_final == D("0.00")
    assert r.capital_credito == c["capital_gracia"]
    assert r.credito_utilizado == c["utilizado"] + c["capital_gracia"]
    assert r.credito_disponible == D(c["limite"]) - r.credito_utilizado


def test_tea01_tabla_23_venta_aprobada_y_disponible():
    c = CASOS_CUOTAS["TEA-01"]
    r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), D("0.00"), D("2840.00"), "CUOTAS", c["compra"], 6)
    assert [f.cuota for f in r.cronograma.filas[:5]] == [D("519.67")] * 5
    assert (r.credito_utilizado, r.credito_disponible) == (D("2899.97"), D("3600.03"))


@pytest.mark.parametrize("caso", list(CASOS_PAGO_UNICO))
def test_venta_pago_unico_de_extremo_a_extremo(caso):
    c = CASOS_PAGO_UNICO[caso]
    r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), c["utilizado"], c["monto"], "UNICO", c["compra"])
    assert r.aprobada
    assert r.ciclo.fecha_pago == c["vencimiento"]
    assert r.pago_unico.monto_vencimiento == c["monto_vencimiento"]
    assert r.pago_unico.interes_compensatorio == c["interes"]
    assert r.gracia is None and r.cronograma is None
    assert r.credito_utilizado == c["utilizado"] + c["monto"]  # el crédito utilizado es capital, no intereses


@pytest.mark.parametrize("caso", list(CASOS_RECHAZO_LIMITE))
def test_venta_rechazada_por_limite(caso):
    monto, limite, utilizado, _, exceso = CASOS_RECHAZO_LIMITE[caso]
    tasa = Tasa.efectiva("18", "ANUAL") if caso.startswith("TEA") else Tasa.nominal("24", "ANUAL", "MENSUAL")
    r = simular_venta_credito(condicion(limite, tasa, TEA_MORA), utilizado, monto, "CUOTAS", datetime(2026, 10, 2, 10), 6)
    assert not r.aprobada
    assert r.motivo == "La operación excede el límite de crédito"
    assert r.exceso == exceso
    assert r.cronograma is None and r.credito_utilizado is None


def test_capital_financiado_que_excede_el_limite_se_rechaza():
    """7.11: segunda validación con P'. 6,400 cabe en 6,500, pero 6,400 · (1 + TEM) no."""
    c = CASOS_CUOTAS["TEA-01"]
    r = simular_venta_credito(condicion("6500.00", c["tasa"], c["mora"]), D("0.00"), D("6400.00"), "CUOTAS", c["compra"], 6)
    assert not r.aprobada
    assert r.motivo == "El capital financiado excede el límite de crédito"
    assert r.gracia.capital_capitalizado == D("6535.15")
    assert r.exceso == D("35.15")


def test_cuotas_sobre_el_plazo_maximo_se_rechazan():
    c = CASOS_CUOTAS["TEA-01"]
    r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"], plazo=3), D("0"), c["monto"], "CUOTAS", c["compra"], 6)
    assert not r.aprobada and r.motivo == "El número de cuotas no está permitido"


def test_modalidad_no_permitida_por_un_producto():
    c = CASOS_CUOTAS["TEA-01"]
    r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), D("0"), c["monto"], "CUOTAS", c["compra"], 6,
                              modalidades_productos=["AMBAS", "UNICO"])
    assert not r.aprobada


def test_venta_en_cuotas_sin_numero_de_cuotas():
    c = CASOS_CUOTAS["TEA-01"]
    with pytest.raises(DatoFinancieroInvalido):
        simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), D("0"), c["monto"], "CUOTAS", c["compra"])


# ---------- Prevención de la doble capitalización ----------

def test_la_gracia_se_capitaliza_una_sola_vez():
    c = CASOS_CUOTAS["TEA-01"]
    real = operaciones.capitalizar_gracia
    with mock.patch.object(operaciones, "capitalizar_gracia", wraps=real) as espia:
        r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), D("0"), c["monto"], "CUOTAS", c["compra"], 6)
    assert espia.call_count == 1
    # El cronograma parte de P' = 2,899.97, no de P' capitalizado otra vez (2,961.21)
    assert r.cronograma.capital_financiado == D("2899.97")
    assert r.cronograma.filas[0].saldo_inicial == D("2899.97")
    assert r.cronograma.filas[0].interes == D("61.24")


def test_el_cronograma_no_capitaliza_la_gracia():
    """generar_cronograma_frances recibe P' y no depende de la fecha de compra: no puede volver a capitalizar."""
    c = CASOS_CUOTAS["TEA-03"]
    cr = operaciones.generar_cronograma_frances(c["capital_gracia"], 3, c["tasa"], c["pago_ciclo"], 5)
    assert cr.capital_financiado == c["capital_gracia"]
    assert cr.total_amortizacion == c["capital_gracia"]


def test_gracia_y_primera_cuota_no_se_superponen():
    """La gracia cubre compra -> pago del ciclo; la cuota 1 cubre pago del ciclo -> un mes después."""
    for c in CASOS_CUOTAS.values():
        r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), c["utilizado"], c["monto"], "CUOTAS",
                                  c["compra"], c["n"])
        assert dias_comerciales(c["compra"], r.ciclo.fecha_pago) == r.gracia.dias_gracia
        assert dias_comerciales(r.ciclo.fecha_pago, r.cronograma.filas[0].fecha_vencimiento) == 30


def test_interes_total_es_gracia_mas_cronograma():
    c = CASOS_CUOTAS["TEA-01"]
    r = simular_venta_credito(condicion(c["limite"], c["tasa"], c["mora"]), D("0"), c["monto"], "CUOTAS", c["compra"], 6)
    assert r.gracia.interes_capitalizado + r.cronograma.total_intereses == c["interes_total"]  # 59.97 + 218.07 = 278.04


def test_venta_con_cronograma_inviable_es_rechazo_de_negocio():
    """Auditoría A3: S/ 1.00 a 36 cuotas no puede tener cuotas de al menos un céntimo que cuadren."""
    t = Tasa.efectiva("0", "ANUAL")
    cond = CondicionCredito(limite_credito=D("100.00"), plazo_maximo_meses=36, tasa_compensatoria=t,
                            tasa_moratoria=TEA_MORA, dia_corte=30, dia_pago=5)
    r = simular_venta_credito(cond, D("0.00"), D("1.00"), "CUOTAS", datetime(2026, 9, 5, 10), 36)
    assert not r.aprobada
    assert r.motivo.startswith("Cronograma inviable")
    assert r.credito_utilizado is None
