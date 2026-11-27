"""Inserción y consulta de datos de prueba con los casos del Hito 1."""

from datetime import date, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import func, select, text

from app.db.modelos import (
    Auditoria,
    EstadoCuenta,
    EstadoCuentaDetalle,
    MovimientoCuenta,
    ObligacionPago,
    Pago,
    Venta,
)
from app.finanzas import Obligacion, Tasa, registrar_pago
from app.tiempo import a_hora_local, a_instante

from ..casos_hito1 import CASOS_CUOTAS
from .datos import condicion_del_motor, crear_cliente, crear_condicion, crear_negocio, crear_producto, registrar_venta

pytestmark = pytest.mark.integracion


def _escenario_tea01(s):
    negocio = crear_negocio(s)
    cliente = crear_cliente(s, negocio)
    cond = crear_condicion(s, cliente)
    # P = 2 x 1,250.00 + 3 x 113.33 + ... = 2,840.00 (TEA-01)
    p1 = crear_producto(s, negocio, "ARROZ", "1250.00")
    p2 = crear_producto(s, negocio, "ACEITE", "113.33")
    p3 = crear_producto(s, negocio, "BOLSA", "0.01")
    venta, r = registrar_venta(
        s, negocio, cliente, cond, [(p1, D("2")), (p2, D("3")), (p3, D("1"))], "CUOTAS",
        datetime(2026, 9, 5, 10, 0), numero_cuotas=6,
    )
    return negocio, cliente, cond, venta, r


def test_venta_tea01_se_guarda_y_se_lee_sin_perder_precision(sesion):
    negocio, cliente, cond, venta, r = _escenario_tea01(sesion)
    sesion.expire_all()
    v = sesion.get(Venta, venta.id_venta)
    assert v.monto_venta == D("2840.00")         # P
    assert v.monto_financiado == D("2899.97")    # P'
    assert v.monto_venta != v.monto_financiado
    assert v.dias_gracia == 30
    # TEM = 2.1116421751...%: con 9 decimales 2.111642175 (con 7, 2.1116422, el valor del Hito 1)
    assert v.tasa_aplicada == D("2.111642175")
    assert v.fecha_pago_ciclo == date(2026, 10, 5)
    assert a_hora_local(v.fecha_corte_ciclo, negocio.zona_horaria) == datetime(2026, 9, 30, 23, 59)
    assert sum(d.subtotal for d in v.detalles) == v.monto_venta

    esperadas = CASOS_CUOTAS["TEA-01"]["filas"]
    filas = [(o.numero_cuota, o.saldo_inicial, o.interes_compensatorio, o.amortizacion, o.monto_total, o.saldo_pendiente)
             for o in v.obligaciones]
    assert filas == [(n, D(a), D(b), D(c), D(d), D(e)) for n, a, b, c, d, e in esperadas]
    assert [o.fecha_vencimiento for o in v.obligaciones][0] == date(2026, 11, 5)
    assert all(isinstance(o.amortizacion, D) for o in v.obligaciones)


def test_credito_utilizado_derivado_desde_la_base(sesion):
    """8.2: el crédito utilizado es la suma de las amortizaciones pendientes (P', no P)."""
    negocio, cliente, cond, venta, _ = _escenario_tea01(sesion)
    utilizado = sesion.scalar(
        select(func.sum(ObligacionPago.amortizacion))
        .join(Venta, (Venta.id_negocio == ObligacionPago.id_negocio) & (Venta.id_venta == ObligacionPago.id_venta))
        .where(Venta.id_cliente == cliente.id_cliente, ObligacionPago.estado != "PAGADA")
    )
    assert utilizado == D("2899.97")
    assert cond.limite_credito - utilizado == D("3600.03")


def test_pago_de_la_cuota_1_y_movimientos(sesion):
    negocio, cliente, cond, venta, r = _escenario_tea01(sesion)
    cuota1 = venta.obligaciones[0]
    pago_local = datetime(2026, 11, 5, 9, 0)
    resultado = registrar_pago(
        Obligacion(cuota1.amortizacion, cuota1.interes_compensatorio, cuota1.fecha_vencimiento),
        pago_local.date(), D("520.00"), condicion_del_motor(cond).tasa_moratoria, cond.limite_credito, D("2899.97"),
    )
    imp = resultado.imputacion
    pago = Pago(
        id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, id_obligacion=cuota1.id_obligacion,
        fecha_pago=a_instante(pago_local),
        monto_pagado=imp.monto_entregado, monto_interes_moratorio=imp.a_interes_moratorio,
        monto_interes_compensatorio=imp.a_interes_compensatorio, monto_capital=imp.a_capital, excedente=imp.excedente,
    )
    sesion.add(pago)
    cuota1.estado = "PAGADA"
    cuota1.dias_mora = resultado.liquidacion.dias_mora
    cuota1.interes_moratorio = resultado.liquidacion.interes_moratorio
    sesion.flush()
    sesion.add_all([
        MovimientoCuenta(id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, id_venta=venta.id_venta,
                         tipo_movimiento="VENTA", fecha=venta.fecha_hora_venta, monto=D("2899.97"), saldo_resultante=D("2899.97")),
        MovimientoCuenta(id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, id_pago=pago.id_pago,
                         tipo_movimiento="PAGO", fecha=pago.fecha_pago, monto=D("519.67"), saldo_resultante=D("2380.30")),
    ])
    sesion.flush()
    sesion.expire_all()
    leido = sesion.get(Pago, pago.id_pago)
    assert (leido.monto_pagado, leido.monto_interes_moratorio, leido.monto_interes_compensatorio,
            leido.monto_capital, leido.excedente) == (D("520.00"), D("0.00"), D("61.24"), D("458.43"), D("0.33"))
    assert leido.obligacion.estado == "PAGADA"


def test_pago_unico_tea02_con_mora(sesion):
    negocio = crear_negocio(sesion)
    cliente = crear_cliente(sesion, negocio)
    cond = crear_condicion(sesion, cliente, limite="5000.00", tasa=Tasa.efectiva("24", "ANUAL"))  # TEA-02
    prod = crear_producto(sesion, negocio, "LOTE", "1500.00", modalidad="UNICO")
    venta, r = registrar_venta(sesion, negocio, cliente, cond, [(prod, D("1"))], "UNICO",
                               datetime(2026, 9, 12, 10, 0), credito_utilizado=D("828.00"))
    ob = venta.obligaciones[0]
    assert (ob.tipo_obligacion, ob.amortizacion, ob.interes_compensatorio, ob.monto_total) == (
        "UNICO", D("1500.00"), D("20.76"), D("1520.76"))
    assert venta.monto_financiado == venta.monto_venta == D("1500.00")  # P' = P en pago único
    assert venta.dias_gracia == 23
    res = registrar_pago(Obligacion(ob.amortizacion, ob.interes_compensatorio, ob.fecha_vencimiento),
                         date(2026, 10, 15), D("1528.33"), Tasa.efectiva("1.5", "MENSUAL"), cond.limite_credito, D("2328.00"))
    imp = res.imputacion
    sesion.add(Pago(id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, id_obligacion=ob.id_obligacion,
                    fecha_pago=a_instante(datetime(2026, 10, 15, 12, 0)), monto_pagado=imp.monto_entregado,
                    monto_interes_moratorio=imp.a_interes_moratorio, monto_interes_compensatorio=imp.a_interes_compensatorio,
                    monto_capital=imp.a_capital, excedente=imp.excedente))
    ob.estado, ob.dias_mora, ob.interes_moratorio = "PAGADA", res.liquidacion.dias_mora, res.liquidacion.interes_moratorio
    sesion.flush()
    sesion.expire_all()
    ob = sesion.get(ObligacionPago, ob.id_obligacion)
    assert (ob.dias_mora, ob.interes_moratorio) == (10, D("7.57"))
    assert ob.pago.monto_interes_moratorio == D("7.57")


def test_listado_de_pago_del_corte_de_octubre_se_reconstruye(sesion):
    """Tabla 23 (7.12): en el corte de octubre, la cuota 1 de TEA-01 es 519.67 = 458.43 + 61.24."""
    negocio, cliente, cond, venta, _ = _escenario_tea01(sesion)
    corte = a_instante(datetime(2026, 10, 30, 23, 59))
    cuota1 = venta.obligaciones[0]
    ec = EstadoCuenta(id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, fecha_corte=corte,
                      fecha_pago=date(2026, 11, 5), total_capital=D("458.43"), total_compensatorio=D("61.24"),
                      total_moratorio=D("0.00"), total_pagar=D("519.67"))
    sesion.add(ec)
    sesion.flush()
    sesion.add(EstadoCuentaDetalle(id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente,
                                   id_estado_cuenta=ec.id_estado_cuenta,
                                   id_obligacion=cuota1.id_obligacion, orden=1, fecha_vencimiento=cuota1.fecha_vencimiento,
                                   capital=cuota1.amortizacion, interes_compensatorio=cuota1.interes_compensatorio,
                                   dias_mora=0, interes_moratorio=D("0.00"), total=cuota1.monto_total))
    sesion.flush()
    sesion.expire_all()
    leido = sesion.scalars(select(EstadoCuenta).where(EstadoCuenta.id_cliente == cliente.id_cliente,
                                                      EstadoCuenta.fecha_corte == corte)).one()
    assert leido.total_pagar == D("519.67")
    assert [(d.orden, d.capital, d.interes_compensatorio, d.total) for d in leido.detalles] == [
        (1, D("458.43"), D("61.24"), D("519.67"))]
    assert sum(d.total for d in leido.detalles) == leido.total_pagar


def test_auditoria_guarda_detalle_estructurado(sesion):
    negocio, cliente, cond, venta, r = _escenario_tea01(sesion)
    sesion.add(Auditoria(id_usuario=negocio.id_usuario_admin, id_negocio=negocio.id_negocio, entidad="venta",
                         id_registro=venta.id_venta, accion="VENTA", ip="127.0.0.1",
                         detalle={"P": "2840.00", "P_prima": "2899.97", "cuotas": 6, "cuota": "519.67"}))
    sesion.add(Auditoria(entidad="usuario", accion="LOGIN_FALLIDO", detalle={"email": "desconocido@correo.pe"}))
    sesion.flush()
    # Acotada a esta venta: otras pruebas confirman auditoría real (inalterable) en la base de pruebas.
    fila = sesion.scalars(select(Auditoria).where(Auditoria.accion == "VENTA",
                                                  Auditoria.id_registro == venta.id_venta)).one()
    assert fila.detalle["P_prima"] == "2899.97"
    assert fila.fecha_hora.tzinfo is not None
    consulta_json = sesion.scalar(text("SELECT count(*) FROM auditoria WHERE detalle->>'cuota' = '519.67' "
                                       "AND id_registro = :v"), {"v": venta.id_venta})
    assert consulta_json == 1
