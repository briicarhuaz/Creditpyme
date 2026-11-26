"""Titularidad dentro del mismo negocio (auditoría A1, A2), auditoría (A6), fechas locales (A5),
listados con varios ciclos (B4) y casos límite del motor persistidos (B6)."""

from datetime import date, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import select, text

from app.db.modelos import Auditoria, EstadoCuenta, EstadoCuentaDetalle, MovimientoCuenta, Negocio, ObligacionPago, Pago
from app.finanzas import Obligacion, Tasa, liquidar_obligacion
from app.tiempo import a_instante

from .datos import crear_cliente, crear_condicion, crear_negocio, crear_producto, registrar_venta
from .test_restricciones import violacion

pytestmark = pytest.mark.integracion

MORA = Tasa.efectiva("1.5", "MENSUAL")


@pytest.fixture
def dos_clientes(sesion):
    """Un negocio, dos clientes con condición TEA-01 y una venta TEA-01 (6 cuotas) del cliente 1."""
    neg = crear_negocio(sesion)
    c1, c2 = crear_cliente(sesion, neg, "40000001"), crear_cliente(sesion, neg, "40000002")
    k1, k2 = crear_condicion(sesion, c1), crear_condicion(sesion, c2)
    prod = crear_producto(sesion, neg, "P", "2840.00")
    venta, _ = registrar_venta(sesion, neg, c1, k1, [(prod, D("1"))], "CUOTAS", datetime(2026, 9, 5, 10, 0), 6)
    return dict(neg=neg, c1=c1, c2=c2, k1=k1, k2=k2, prod=prod, venta=venta)


# ---------------- A1 / A2: titularidad entre clientes del mismo negocio ----------------

def test_una_obligacion_no_puede_atribuirse_a_otro_cliente(sesion, dos_clientes):
    d = dos_clientes
    violacion(sesion, "fk_obligacion_venta_cliente", lambda: sesion.add(ObligacionPago(
        id_negocio=d["neg"].id_negocio, id_cliente=d["c2"].id_cliente, id_venta=d["venta"].id_venta,
        tipo_obligacion="CUOTA", numero_cuota=7, fecha_vencimiento=date(2027, 5, 5), saldo_inicial=D("1.00"),
        interes_compensatorio=D("0.00"), amortizacion=D("1.00"), monto_total=D("1.00"), saldo_pendiente=D("0.00"))))


def test_un_cliente_no_paga_la_obligacion_de_otro(sesion, dos_clientes):
    d = dos_clientes
    ob = d["venta"].obligaciones[0]
    violacion(sesion, "fk_pago_obligacion_cliente", lambda: sesion.add(Pago(
        id_negocio=d["neg"].id_negocio, id_cliente=d["c2"].id_cliente, id_obligacion=ob.id_obligacion,
        fecha_pago=a_instante(datetime(2026, 11, 5, 9, 0)), monto_pagado=D("519.67"),
        monto_interes_moratorio=D("0"), monto_interes_compensatorio=D("61.24"), monto_capital=D("458.43"),
        excedente=D("0"))))


def test_un_movimiento_no_referencia_la_venta_de_otro_cliente(sesion, dos_clientes):
    d = dos_clientes
    violacion(sesion, "fk_movimiento_venta_cliente", lambda: sesion.add(MovimientoCuenta(
        id_negocio=d["neg"].id_negocio, id_cliente=d["c2"].id_cliente, id_venta=d["venta"].id_venta,
        tipo_movimiento="VENTA", monto=D("2899.97"), saldo_resultante=D("2899.97"))))


def test_un_abono_referencia_solo_su_pago(sesion, dos_clientes):
    d = dos_clientes
    ob = d["venta"].obligaciones[0]
    pago = Pago(id_negocio=d["neg"].id_negocio, id_cliente=d["c1"].id_cliente, id_obligacion=ob.id_obligacion,
                fecha_pago=a_instante(datetime(2026, 11, 5, 9, 0)), monto_pagado=D("519.67"),
                monto_interes_moratorio=D("0"), monto_interes_compensatorio=D("61.24"), monto_capital=D("458.43"),
                excedente=D("0"))
    sesion.add(pago)
    sesion.flush()
    violacion(sesion, "ck_movimiento_cuenta_venta_solo_en_cargos", lambda: sesion.add(MovimientoCuenta(
        id_negocio=d["neg"].id_negocio, id_cliente=d["c1"].id_cliente, id_pago=pago.id_pago,
        id_venta=d["venta"].id_venta, tipo_movimiento="PAGO", monto=D("519.67"), saldo_resultante=D("2380.30"))))
    violacion(sesion, "fk_movimiento_pago_cliente", lambda: sesion.add(MovimientoCuenta(
        id_negocio=d["neg"].id_negocio, id_cliente=d["c2"].id_cliente, id_pago=pago.id_pago,
        tipo_movimiento="PAGO", monto=D("519.67"), saldo_resultante=D("0.00"))))


def test_un_listado_no_incluye_obligaciones_de_otro_cliente(sesion, dos_clientes):
    d = dos_clientes
    ec2 = EstadoCuenta(id_negocio=d["neg"].id_negocio, id_cliente=d["c2"].id_cliente,
                       fecha_corte=a_instante(datetime(2026, 10, 30, 23, 59)), fecha_pago=date(2026, 11, 5),
                       total_capital=D("458.43"), total_compensatorio=D("61.24"), total_moratorio=D("0"),
                       total_pagar=D("519.67"))
    sesion.add(ec2)
    sesion.flush()
    ob = d["venta"].obligaciones[0]  # deuda del cliente 1
    violacion(sesion, "fk_ec_detalle_obligacion_cliente", lambda: sesion.add(EstadoCuentaDetalle(
        id_negocio=d["neg"].id_negocio, id_cliente=d["c2"].id_cliente, id_estado_cuenta=ec2.id_estado_cuenta,
        id_obligacion=ob.id_obligacion, orden=1, fecha_vencimiento=ob.fecha_vencimiento, capital=ob.amortizacion,
        interes_compensatorio=ob.interes_compensatorio, dias_mora=0, interes_moratorio=D("0"), total=ob.monto_total)))


# ---------------- B4: listados de dos ciclos, con mora, y conservación del listado anterior ----------------

def _listado(sesion, d, corte_local: datetime, fecha_pago: date, obligaciones: list[ObligacionPago]) -> EstadoCuenta:
    """Guarda el listado de un corte con el motor: mora de cada obligación vencida a la fecha de corte (7.12)."""
    filas = []
    for ob in obligaciones:
        liq = liquidar_obligacion(Obligacion(ob.amortizacion, ob.interes_compensatorio, ob.fecha_vencimiento),
                                  corte_local.date(), MORA)
        filas.append((ob, liq))
    tot = lambda campo: sum((getattr(liq, campo) for _, liq in filas), D("0.00"))
    ec = EstadoCuenta(id_negocio=d["neg"].id_negocio, id_cliente=d["c1"].id_cliente, fecha_corte=a_instante(corte_local),
                      fecha_pago=fecha_pago, total_capital=tot("capital"), total_compensatorio=tot("interes_compensatorio"),
                      total_moratorio=tot("interes_moratorio"), total_pagar=tot("total_exigible"))
    sesion.add(ec)
    sesion.flush()
    for orden, (ob, liq) in enumerate(sorted(filas, key=lambda f: f[0].fecha_vencimiento), start=1):
        sesion.add(EstadoCuentaDetalle(
            id_negocio=d["neg"].id_negocio, id_cliente=d["c1"].id_cliente, id_estado_cuenta=ec.id_estado_cuenta,
            id_obligacion=ob.id_obligacion, orden=orden, fecha_vencimiento=ob.fecha_vencimiento, capital=liq.capital,
            interes_compensatorio=liq.interes_compensatorio, dias_mora=liq.dias_mora,
            interes_moratorio=liq.interes_moratorio, total=liq.total_exigible))
    sesion.flush()
    return ec


def test_listados_de_dos_ciclos_con_cuota_vencida_y_pago_posterior(sesion, dos_clientes):
    d = dos_clientes
    c1, c2 = d["venta"].obligaciones[0], d["venta"].obligaciones[1]
    # Corte de octubre: cuota 1 (vence 05/11), sin mora.
    oct_ = _listado(sesion, d, datetime(2026, 10, 30, 23, 59), date(2026, 11, 5), [c1])
    # La cuota 1 no se paga. Corte de noviembre: cuota 2 del ciclo y cuota 1 vencida con 25 días de mora
    # (30/360 del 05/11 al 30/11), calculada sobre su cuota completa de 519.67.
    nov = _listado(sesion, d, datetime(2026, 11, 30, 23, 59), date(2026, 12, 5), [c2, c1])
    esperado_mora = liquidar_obligacion(Obligacion(D("458.43"), D("61.24"), date(2026, 11, 5)), date(2026, 11, 30), MORA)
    assert esperado_mora.dias_mora == 25
    # Pago posterior de la cuota 1 (10/12, 35 días de mora).
    liq_pago = liquidar_obligacion(Obligacion(D("458.43"), D("61.24"), date(2026, 11, 5)), date(2026, 12, 10), MORA)
    sesion.add(Pago(id_negocio=d["neg"].id_negocio, id_cliente=d["c1"].id_cliente, id_obligacion=c1.id_obligacion,
                    fecha_pago=a_instante(datetime(2026, 12, 10, 9, 0)), monto_pagado=liq_pago.total_exigible,
                    monto_interes_moratorio=liq_pago.interes_moratorio,
                    monto_interes_compensatorio=liq_pago.interes_compensatorio, monto_capital=liq_pago.capital,
                    excedente=D("0.00")))
    c1.estado, c1.dias_mora, c1.interes_moratorio = "PAGADA", liq_pago.dias_mora, liq_pago.interes_moratorio
    sesion.flush()
    sesion.expire_all()

    listados = sesion.scalars(select(EstadoCuenta).where(EstadoCuenta.id_cliente == d["c1"].id_cliente)
                              .order_by(EstadoCuenta.fecha_corte)).all()
    assert [ec.id_estado_cuenta for ec in listados] == [oct_.id_estado_cuenta, nov.id_estado_cuenta]
    # Octubre se conserva tal como se generó, aunque la cuota 1 tenga hoy mora y esté pagada.
    assert [(x.orden, x.total, x.interes_moratorio) for x in listados[0].detalles] == [(1, D("519.67"), D("0.00"))]
    assert listados[0].total_pagar == D("519.67")
    # Noviembre: ordenado por vencimiento; la cuota 1 vencida con su mora como concepto separado.
    det = listados[1].detalles
    assert [x.fecha_vencimiento for x in det] == [date(2026, 11, 5), date(2026, 12, 5)]
    assert (det[0].dias_mora, det[0].interes_moratorio) == (25, esperado_mora.interes_moratorio)
    assert det[0].interes_moratorio > 0 and det[1].interes_moratorio == D("0.00")
    assert listados[1].total_moratorio == esperado_mora.interes_moratorio
    assert listados[1].total_pagar == D("519.67") * 2 + esperado_mora.interes_moratorio
    assert sum(x.total for x in det) == listados[1].total_pagar
    # El pago registra la mora a la fecha real de pago, distinta de la del listado.
    pagada = sesion.get(ObligacionPago, c1.id_obligacion)
    assert pagada.dias_mora == 35 and pagada.interes_moratorio == liq_pago.interes_moratorio


# ---------------- A6: auditoría sin usuario solo donde se justifica ----------------

@pytest.mark.parametrize("accion", ["VENTA", "PAGO", "BAJA", "MODIFICACION", "LOGIN"])
def test_auditoria_exige_usuario_salvo_acceso_fallido_o_corte(sesion, accion):
    violacion(sesion, "ck_auditoria_usuario_requerido",
              lambda: sesion.add(Auditoria(entidad="venta", accion=accion, detalle={})))


@pytest.mark.parametrize("accion", ["LOGIN_FALLIDO", "CORTE"])
def test_auditoria_sin_usuario_permitida(sesion, accion):
    sesion.add(Auditoria(entidad="sistema", accion=accion, detalle={"motivo": "prueba"}))
    sesion.flush()


# ---------------- A5: fecha de afiliación local y zona horaria válida ----------------

def test_fecha_de_afiliacion_por_defecto_es_la_fecha_de_lima(sesion):
    neg = crear_negocio(sesion, "Z", "20999999999")
    sesion.refresh(neg)
    fecha_lima = sesion.scalar(text("SELECT (now() AT TIME ZONE 'America/Lima')::date"))
    assert neg.fecha_afiliacion == fecha_lima


def test_zona_horaria_invalida_se_rechaza():
    with pytest.raises(ValueError, match="zona horaria"):
        Negocio(zona_horaria="Lima/Peru")
    assert Negocio(zona_horaria="America/Bogota").zona_horaria == "America/Bogota"


# ---------------- B6: casos límite del motor persistidos ----------------

def test_tasa_cero_y_una_sola_cuota(sesion):
    neg = crear_negocio(sesion, "C", "20888888888")
    cli = crear_cliente(sesion, neg)
    cond = crear_condicion(sesion, cli, limite="1000.00", tasa=Tasa.efectiva("0", "ANUAL"))
    prod = crear_producto(sesion, neg, "X", "300.00")
    venta, _ = registrar_venta(sesion, neg, cli, cond, [(prod, D("1"))], "CUOTAS", datetime(2026, 9, 5, 10, 0), 1)
    assert (venta.monto_venta, venta.monto_financiado, venta.tasa_aplicada) == (D("300.00"), D("300.00"), D("0E-9"))
    [ob] = venta.obligaciones
    assert (ob.interes_compensatorio, ob.amortizacion, ob.monto_total, ob.saldo_pendiente) == (
        D("0.00"), D("300.00"), D("300.00"), D("0.00"))


def test_tasas_nominales_con_capitalizacion_moratoria(sesion):
    """TN-01 completo con tasa moratoria nominal (12 % anual cap. mensual) guardado y leído."""
    neg = crear_negocio(sesion, "N", "20777777777")
    cli = crear_cliente(sesion, neg)
    cond = crear_condicion(sesion, cli, limite="5000.00", tasa=Tasa.nominal("24", "ANUAL", "MENSUAL"),
                           mora=Tasa.nominal("12", "ANUAL", "MENSUAL"))
    prod = crear_producto(sesion, neg, "TN01", "2000.00")
    venta, _ = registrar_venta(sesion, neg, cli, cond, [(prod, D("1"))], "CUOTAS", datetime(2026, 9, 10, 10, 0), 4,
                               credito_utilizado=D("500.00"))
    assert venta.monto_financiado == D("2033.28") and venta.tasa_aplicada == D("2.000000000")
    assert [o.monto_total for o in venta.obligaciones] == [D("533.99")] * 4
    assert (cond.frecuencia_capitalizacion, cond.frecuencia_capitalizacion_moratoria) == ("MENSUAL", "MENSUAL")


def test_modalidad_del_producto_se_respeta_al_registrar(sesion):
    neg = crear_negocio(sesion, "M", "20666666666")
    cli = crear_cliente(sesion, neg)
    cond = crear_condicion(sesion, cli)
    solo_unico = crear_producto(sesion, neg, "U", "100.00", modalidad="UNICO")
    with pytest.raises(AssertionError, match="modalidad"):
        registrar_venta(sesion, neg, cli, cond, [(solo_unico, D("1"))], "CUOTAS", datetime(2026, 9, 5, 10, 0), 3)
