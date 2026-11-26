"""Datos de prueba verificados del Hito 1 (informe CreditPyme_Hito1, sección 6.4 y Tablas 17-23).

Los valores esperados se copian del informe sin recalcular; las pruebas
comprueban que el motor los reproduce. D() evita cualquier float.

Excepciones, marcadas así para no confundirlas con datos del informe:
- ``tasa_gracia``: tasa efectiva de los días de gracia a 9 decimales. El informe
  solo la publica para TEA-01 (30 días = TEM 2.1116422 %); en los demás casos es
  un valor intermedio recalculado de forma independiente (Decimal, 34 dígitos)
  y sirve para comprobar el paso intermedio entre P y P'.
- Hora de compra: el informe da 09:30 (TEA-03, Tabla 23) y 10:00 (TEA-05,
  Tabla 18); para los demás casos se usa 10:00, que no altera el ciclo.
"""

from datetime import date, datetime, time
from decimal import Decimal as D

from app.finanzas import CondicionCredito, Tasa

TEA_MORA = Tasa.efectiva("1.5", "MENSUAL")  # Tasa moratoria de los casos TEA: 1.50 % mensual efectiva
TN_MORA = Tasa.nominal("12", "ANUAL", "MENSUAL")  # Casos TN: 12 % anual nominal, cap. mensual

# Corte día 30 a las 23:59 y pago día 5: reproduce todas las fechas de 6.4
# (corte 30/09 -> pago 05/10; corte 30/10 -> pago 05/11).
CORTE_30_PAGO_5 = dict(dia_corte=30, hora_corte=time(23, 59), dia_pago=5)


def condicion(limite: str, tasa: Tasa, mora: Tasa, plazo: int = 12) -> CondicionCredito:
    return CondicionCredito(
        limite_credito=D(limite), plazo_maximo_meses=plazo, tasa_compensatoria=tasa, tasa_moratoria=mora, **CORTE_30_PAGO_5
    )


# Cronogramas esperados: (n, saldo inicial, interés, amortización, cuota, saldo final)
CASOS_CUOTAS = {
    "TEA-01": dict(
        monto=D("2840.00"), limite="6500.00", utilizado=D("0.00"),
        tasa=Tasa.efectiva("28.5", "ANUAL"), mora=TEA_MORA,
        compra=datetime(2026, 9, 5, 10, 0), pago_ciclo=date(2026, 10, 5), dias_gracia=30,
        tasa_gracia=D("0.021116422"),
        capital_gracia=D("2899.97"), tem_pct=D("2.1116422"), n=6, cuota=D("519.67"),
        filas=[
            (1, "2899.97", "61.24", "458.43", "519.67", "2441.54"),
            (2, "2441.54", "51.56", "468.11", "519.67", "1973.43"),
            (3, "1973.43", "41.67", "478.00", "519.67", "1495.43"),
            (4, "1495.43", "31.58", "488.09", "519.67", "1007.34"),
            (5, "1007.34", "21.27", "498.40", "519.67", "508.94"),
            (6, "508.94", "10.75", "508.94", "519.69", "0.00"),
        ],
        primer_vencimiento=date(2026, 11, 5),
        total_cuotas=D("3118.04"), interes_total=D("278.04"),
    ),
    "TEA-03": dict(
        monto=D("1200.00"), limite="3500.00", utilizado=D("500.00"),
        tasa=Tasa.efectiva("30", "ANUAL"), mora=TEA_MORA,
        compra=datetime(2026, 10, 2, 9, 30), pago_ciclo=date(2026, 11, 5), dias_gracia=33,
        tasa_gracia=D("0.024341593"),
        capital_gracia=D("1229.21"), tem_pct=D("2.2104451"), n=3, cuota=D("427.98"),
        filas=[
            (1, "1229.21", "27.17", "400.81", "427.98", "828.40"),
            (2, "828.40", "18.31", "409.67", "427.98", "418.73"),
            (3, "418.73", "9.26", "418.73", "427.99", "0.00"),
        ],
        primer_vencimiento=date(2026, 12, 5),
        total_cuotas=D("1283.95"), interes_total=D("83.95"),
    ),
    "TEA-05": dict(
        monto=D("1000.00"), limite="5000.00", utilizado=D("0.00"),  # límite no informado en Tabla 18: cualquiera suficiente
        tasa=Tasa.efectiva("28.5", "ANUAL"), mora=TEA_MORA,
        compra=datetime(2026, 10, 31, 10, 0), pago_ciclo=date(2026, 12, 5), dias_gracia=35,
        tasa_gracia=D("0.024678925"),
        capital_gracia=D("1024.68"), tem_pct=D("2.1116422"), n=3, cuota=D("356.09"),
        filas=[
            (1, "1024.68", "21.64", "334.45", "356.09", "690.23"),
            (2, "690.23", "14.58", "341.51", "356.09", "348.72"),
            (3, "348.72", "7.36", "348.72", "356.08", "0.00"),
        ],
        primer_vencimiento=date(2027, 1, 5),
        total_cuotas=D("1068.26"), interes_total=D("68.26"),
    ),
    "TN-01": dict(
        monto=D("2000.00"), limite="5000.00", utilizado=D("500.00"),
        tasa=Tasa.nominal("24", "ANUAL", "MENSUAL"), mora=TN_MORA,
        compra=datetime(2026, 9, 10, 10, 0), pago_ciclo=date(2026, 10, 5), dias_gracia=25,
        tasa_gracia=D("0.016639103"),
        capital_gracia=D("2033.28"), tem_pct=D("2.0000000"), n=4, cuota=D("533.99"),
        filas=[
            (1, "2033.28", "40.67", "493.32", "533.99", "1539.96"),
            (2, "1539.96", "30.80", "503.19", "533.99", "1036.77"),
            (3, "1036.77", "20.74", "513.25", "533.99", "523.52"),
            (4, "523.52", "10.47", "523.52", "533.99", "0.00"),
        ],
        primer_vencimiento=date(2026, 11, 5),
        total_cuotas=D("2135.96"), interes_total=D("135.96"),
    ),
    "TN-02": dict(
        monto=D("4500.00"), limite="8000.00", utilizado=D("1000.00"),
        tasa=Tasa.nominal("18", "ANUAL", "TRIMESTRAL"), mora=TN_MORA,
        compra=datetime(2026, 9, 15, 10, 0), pago_ciclo=date(2026, 10, 5), dias_gracia=20,
        tasa_gracia=D("0.009829526"),
        capital_gracia=D("4544.23"), tem_pct=D("1.4780462"), n=6, cuota=D("797.03"),
        filas=[
            (1, "4544.23", "67.17", "729.86", "797.03", "3814.37"),
            (2, "3814.37", "56.38", "740.65", "797.03", "3073.72"),
            (3, "3073.72", "45.43", "751.60", "797.03", "2322.12"),
            (4, "2322.12", "34.32", "762.71", "797.03", "1559.41"),
            (5, "1559.41", "23.05", "773.98", "797.03", "785.43"),
            (6, "785.43", "11.61", "785.43", "797.04", "0.00"),
        ],
        primer_vencimiento=date(2026, 11, 5),
        total_cuotas=D("4782.19"), interes_total=D("282.19"),
    ),
}

CASOS_PAGO_UNICO = {
    "TEA-02": dict(
        monto=D("1500.00"), limite="5000.00", utilizado=D("828.00"),
        tasa=Tasa.efectiva("24", "ANUAL"), mora=TEA_MORA,
        compra=datetime(2026, 9, 12, 10, 0), vencimiento=date(2026, 10, 5), dias=23,
        tasa_periodo_pct=None,
        interes=D("20.76"), monto_vencimiento=D("1520.76"),
        pago_real=date(2026, 10, 15), dias_mora=10, mora_esperada=D("7.57"), total=D("1528.33"),
    ),
    "TN-03": dict(
        monto=D("1800.00"), limite="5000.00", utilizado=D("500.00"),
        tasa=Tasa.nominal("30", "ANUAL", "MENSUAL"), mora=TN_MORA,
        compra=datetime(2026, 9, 12, 10, 0), vencimiento=date(2026, 10, 5), dias=23,
        tasa_periodo_pct=D("2.5000000"),
        interes=D("34.40"), monto_vencimiento=D("1834.40"),
        pago_real=date(2026, 10, 15), dias_mora=10, mora_esperada=D("6.09"), total=D("1840.49"),
    ),
}

CASOS_RECHAZO_LIMITE = {
    # (monto, límite, utilizado, disponible esperado, exceso esperado)
    "TEA-04": (D("3200.00"), "5000.00", D("2500.00"), D("2500.00"), D("700.00")),
    "TN-04": (D("6000.00"), "5000.00", D("500.00"), D("4500.00"), D("1500.00")),
}

# Tabla 20: convención 30/360
DIAS_30_360 = [
    (date(2026, 10, 31), date(2026, 11, 5), 5),
    (date(2026, 10, 31), date(2026, 12, 5), 35),
    (date(2027, 2, 28), date(2027, 3, 5), 5),
    (date(2026, 9, 5), date(2026, 10, 5), 30),
    (date(2026, 10, 2), date(2026, 11, 5), 33),
]

# Tabla 21: (caso, día corte, hora corte, día pago, fecha-hora compra, vencimiento esperado, ¿ciclo siguiente?)
FECHAS_LIMITE = [
    ("FL-1", 20, time(18, 0), 26, datetime(2026, 9, 20, 18, 0), date(2026, 9, 26), False),
    ("FL-2", 20, time(18, 0), 26, datetime(2026, 9, 20, 18, 1), date(2026, 10, 26), True),
    ("FL-3", 31, time(23, 59), 10, datetime(2027, 4, 15, 10, 0), date(2027, 5, 10), False),
    ("FL-4", 31, time(23, 59), 29, datetime(2028, 1, 10, 9, 0), date(2028, 2, 29), False),
    ("FL-5", 31, time(23, 59), 29, datetime(2027, 1, 10, 9, 0), date(2027, 2, 28), False),
    ("FL-6", 30, time(23, 59), 5, datetime(2027, 2, 15, 12, 0), date(2027, 3, 5), False),
]
