"""Gracia total capitalizada (6.3.7, 7.4) y método francés (6.3.8-6.3.11, 7.5, 7.6)."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.finanzas import (
    DatoFinancieroInvalido,
    Tasa,
    calcular_cuota_francesa,
    capitalizar_gracia,
    construir_cronograma,
    generar_cronograma_frances,
    redondear_monto,
    tasa_efectiva_mensual,
)
from app.finanzas.tasas import tasa_efectiva_dias

from .casos_hito1 import CASOS_CUOTAS

CASOS = list(CASOS_CUOTAS)


@pytest.mark.parametrize("caso", CASOS)
def test_capital_tras_la_gracia_y_pasos_intermedios(caso):
    c = CASOS_CUOTAS[caso]
    g = capitalizar_gracia(c["monto"], c["tasa"], c["compra"], c["pago_ciclo"])
    assert g.dias_gracia == c["dias_gracia"]
    assert g.tasa_gracia.quantize(D("1e-9")) == c["tasa_gracia"]
    # P' = Redondear2(P · (1 + TEg)), sin redondear la tasa antes
    assert g.capital_capitalizado == redondear_monto(c["monto"] * (1 + g.tasa_gracia))
    assert g.capital_capitalizado == c["capital_gracia"]
    assert g.interes_capitalizado == c["capital_gracia"] - c["monto"]


def test_tea01_gracia_de_30_dias_equivale_a_la_tem():
    c = CASOS_CUOTAS["TEA-01"]
    g = capitalizar_gracia(c["monto"], c["tasa"], c["compra"], c["pago_ciclo"])
    assert g.tasa_gracia == tasa_efectiva_mensual(c["tasa"])


def test_sin_dias_de_gracia_no_capitaliza():
    g = capitalizar_gracia(D("1000.00"), Tasa.efectiva("28.5", "ANUAL"), date(2026, 10, 5), date(2026, 10, 5))
    assert g.dias_gracia == 0
    assert g.capital_capitalizado == D("1000.00")


@pytest.mark.parametrize("caso", CASOS)
def test_cuota_francesa(caso):
    c = CASOS_CUOTAS[caso]
    assert calcular_cuota_francesa(c["capital_gracia"], tasa_efectiva_mensual(c["tasa"]), c["n"]) == c["cuota"]


@pytest.mark.parametrize(
    "monto, tasa, compra, pago_ciclo, n, cuota",
    [
        ("2840.00", Tasa.efectiva("28.5", "ANUAL"), date(2026, 9, 5), date(2026, 10, 5), 6, "519.67"),       # TEA-01
        ("1200.00", Tasa.efectiva("30", "ANUAL"), date(2026, 10, 2), date(2026, 11, 5), 3, "427.98"),        # TEA-03
        ("2000.00", Tasa.nominal("24", "ANUAL", "MENSUAL"), date(2026, 9, 10), date(2026, 10, 5), 4, "533.99"),  # TN-01
    ],
)
def test_cuotas_obligatorias_desde_las_entradas(monto, tasa, compra, pago_ciclo, n, cuota):
    """Cuotas exigidas, calculadas desde las entradas literales (sin usar los datos de casos_hito1)."""
    g = capitalizar_gracia(D(monto), tasa, compra, pago_ciclo)
    assert calcular_cuota_francesa(g.capital_capitalizado, tasa_efectiva_mensual(tasa), n) == D(cuota)


@pytest.mark.parametrize("caso", CASOS)
def test_cronograma_fila_por_fila(caso):
    c = CASOS_CUOTAS[caso]
    cr = generar_cronograma_frances(c["capital_gracia"], c["n"], c["tasa"], c["pago_ciclo"], 5)
    assert cr.cuota_base == c["cuota"]
    assert len(cr.filas) == c["n"]
    for fila, esperado in zip(cr.filas, c["filas"]):
        n, si, i, a, cuota, sf = esperado
        assert (fila.numero, fila.saldo_inicial, fila.interes, fila.amortizacion, fila.cuota, fila.saldo_final) == (
            n, D(si), D(i), D(a), D(cuota), D(sf)
        ), f"{caso} cuota {n}"


@pytest.mark.parametrize("caso", CASOS)
def test_invariantes_del_cronograma(caso):
    c = CASOS_CUOTAS[caso]
    cr = generar_cronograma_frances(c["capital_gracia"], c["n"], c["tasa"], c["pago_ciclo"], 5)
    i = tasa_efectiva_mensual(c["tasa"])
    saldo = c["capital_gracia"]
    for fila in cr.filas:
        assert fila.saldo_inicial == saldo                                  # encadenamiento de saldos
        assert fila.interes == redondear_monto(fila.saldo_inicial * i)       # 6.3.9
        assert fila.saldo_final == fila.saldo_inicial - fila.amortizacion    # 6.3.11
        if fila.numero < c["n"]:
            assert fila.cuota == cr.cuota_base                               # cuota constante
            assert fila.amortizacion == fila.cuota - fila.interes            # 6.3.10
        for importe in (fila.saldo_inicial, fila.interes, fila.amortizacion, fila.cuota, fila.saldo_final):
            assert importe.as_tuple().exponent == -2
        saldo = fila.saldo_final
    assert cr.filas[-1].saldo_final == D("0.00")                             # saldo final cero
    assert cr.total_amortizacion == c["capital_gracia"]                      # suma de amortizaciones = P'
    assert cr.total_cuotas == c["total_cuotas"]                              # Tabla 17
    assert cr.total_cuotas - c["monto"] == c["interes_total"]                # Tabla 17
    assert cr.total_intereses == cr.total_cuotas - c["capital_gracia"]


@pytest.mark.parametrize(
    "caso, ultima, diferencia",
    [("TEA-01", "519.69", "0.02"), ("TEA-03", "427.99", "0.01"), ("TEA-05", "356.08", "-0.01"),
     ("TN-01", "533.99", "0.00"), ("TN-02", "797.04", "0.01")],
)
def test_ajuste_de_redondeo_en_la_ultima_cuota(caso, ultima, diferencia):
    """7.6: la última cuota amortiza el saldo exacto y se recalcula (Verificación del cuadre)."""
    c = CASOS_CUOTAS[caso]
    cr = generar_cronograma_frances(c["capital_gracia"], c["n"], c["tasa"], c["pago_ciclo"], 5)
    ultima_fila = cr.filas[-1]
    assert ultima_fila.amortizacion == ultima_fila.saldo_inicial
    assert ultima_fila.cuota == ultima_fila.amortizacion + ultima_fila.interes == D(ultima)
    assert ultima_fila.cuota - cr.cuota_base == D(diferencia)


@pytest.mark.parametrize("caso", CASOS)
def test_fechas_de_vencimiento_mensuales(caso):
    c = CASOS_CUOTAS[caso]
    cr = generar_cronograma_frances(c["capital_gracia"], c["n"], c["tasa"], c["pago_ciclo"], 5)
    primero = c["primer_vencimiento"]
    esperadas = [date(primero.year + (primero.month - 1 + k) // 12, (primero.month - 1 + k) % 12 + 1, 5)
                 for k in range(c["n"])]
    assert [f.fecha_vencimiento for f in cr.filas] == esperadas  # meses consecutivos, sin saltos ni repeticiones


def test_tea01_vencimientos_completos():
    c = CASOS_CUOTAS["TEA-01"]
    cr = generar_cronograma_frances(c["capital_gracia"], 6, c["tasa"], c["pago_ciclo"], 5)
    assert [f.fecha_vencimiento for f in cr.filas] == [
        date(2026, 11, 5), date(2026, 12, 5), date(2027, 1, 5), date(2027, 2, 5), date(2027, 3, 5), date(2027, 4, 5)
    ]


@pytest.mark.parametrize(
    "base, dia, esperadas",
    [
        (date(2027, 1, 29), 29, [date(2027, 2, 28), date(2027, 3, 29), date(2027, 4, 29)]),
        (date(2028, 1, 29), 29, [date(2028, 2, 29), date(2028, 3, 29), date(2028, 4, 29)]),
        (date(2027, 1, 30), 30, [date(2027, 2, 28), date(2027, 3, 30), date(2027, 4, 30)]),
        (date(2027, 11, 30), 30, [date(2027, 12, 30), date(2028, 1, 30), date(2028, 2, 29)]),
    ],
)
def test_vencimientos_dias_29_y_30_con_febrero(base, dia, esperadas):
    cr = construir_cronograma(D("900.00"), D("0.02"), 3, base, dia)
    assert [f.fecha_vencimiento for f in cr.filas] == esperadas


def test_tea05_vencimientos_cruzan_de_anio():
    c = CASOS_CUOTAS["TEA-05"]
    cr = generar_cronograma_frances(c["capital_gracia"], c["n"], c["tasa"], c["pago_ciclo"], 5)
    assert [f.fecha_vencimiento for f in cr.filas] == [date(2027, 1, 5), date(2027, 2, 5), date(2027, 3, 5)]


def test_vencimientos_con_dia_de_pago_31():
    cr = construir_cronograma(D("900.00"), D("0.02"), 3, date(2027, 1, 31), 31)
    assert [f.fecha_vencimiento for f in cr.filas] == [date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30)]


def test_tasa_cero_divide_el_capital_y_cuadra():
    assert calcular_cuota_francesa(D("1000.00"), D("0"), 3) == D("333.33")
    cr = construir_cronograma(D("1000.00"), D("0"), 3)
    assert [f.cuota for f in cr.filas] == [D("333.33"), D("333.33"), D("333.34")]
    assert cr.filas[-1].saldo_final == D("0.00") and cr.total_intereses == 0


def test_una_sola_cuota():
    cr = construir_cronograma(D("1000.00"), D("0.02"), 1)
    assert cr.filas[0].cuota == D("1020.00") and cr.filas[0].saldo_final == D("0.00")


@pytest.mark.parametrize("n", [0, -1, True])
def test_numero_de_cuotas_invalido(n):
    with pytest.raises(DatoFinancieroInvalido):
        calcular_cuota_francesa(D("1000.00"), D("0.02"), n)


def test_capital_y_tasa_invalidos():
    with pytest.raises(DatoFinancieroInvalido):
        calcular_cuota_francesa(D("0"), D("0.02"), 3)
    with pytest.raises(DatoFinancieroInvalido):
        calcular_cuota_francesa(D("100"), D("-0.01"), 3)


@pytest.mark.parametrize("n", [1, 2, 6, 12, 24, 36])
@pytest.mark.parametrize("capital", ["150.00", "2899.97", "12345.67"])
def test_saldo_final_cero_en_plazos_y_montos_diversos(n, capital):
    i = tasa_efectiva_dias(Tasa.efectiva("45", "ANUAL"), 30)
    cr = construir_cronograma(D(capital), i, n)
    assert cr.filas[-1].saldo_final == D("0.00")
    assert cr.total_amortizacion == D(capital)
    assert abs(cr.filas[-1].cuota - cr.cuota_base) <= D("0.01") * n  # el ajuste es de céntimos


# ---------- Casos inviables por importe pequeño y plazo largo (auditoría A3) ----------

@pytest.mark.parametrize("capital, i, n", [("1.00", "0", 36), ("0.01", "0", 36), ("0.30", "0", 12)])
def test_cronograma_inviable_se_rechaza_explicitamente(capital, i, n):
    from app.finanzas import CronogramaInviable, OperacionRechazada
    with pytest.raises(CronogramaInviable) as exc:
        construir_cronograma(D(capital), D(i), n)
    assert isinstance(exc.value, OperacionRechazada)


def test_importe_pequeno_viable_cuadra():
    cr = construir_cronograma(D("1.00"), D("0"), 10)
    assert [f.cuota for f in cr.filas] == [D("0.10")] * 10
    assert cr.filas[-1].saldo_final == D("0.00")


def test_importe_pequeno_con_interes_y_plazo_largo_cuadra():
    cr = construir_cronograma(D("1.00"), D("0.0211164220"), 36)
    assert cr.cuota_base == D("0.04") and cr.filas[-1].cuota == D("0.06")
    assert cr.filas[-1].saldo_final == D("0.00") and cr.total_amortizacion == D("1.00")
