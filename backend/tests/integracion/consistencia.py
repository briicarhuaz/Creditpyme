"""Invariantes financieros para operaciones persistidas por los servicios reales."""

from collections import Counter
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.modelos import (
    DetalleVenta, EstadoCuenta, EstadoCuentaDetalle, MovimientoCuenta,
    ObligacionPago, Pago, Venta,
)
from app.servicios import ventas

CERO = Decimal("0.00")


def verificar_consistencia(sesion: Session, id_negocio: int, id_cliente: int) -> None:
    """Lee nuevamente las filas y afirma las reglas 8.2, 7.10, 7.12 y la cuenta.

    Se invoca después de confirmar la operación, sin cambios ORM pendientes.
    No confirma ni revierte transacciones. La mora del estado es histórica;
    no se compara con la mora actual de una obligación ya pagada.
    """
    sesion.expire_all()

    def filas(modelo):
        return list(sesion.scalars(select(modelo).where(
            modelo.id_negocio == id_negocio, modelo.id_cliente == id_cliente)))

    operaciones = filas(Venta)
    obligaciones = filas(ObligacionPago)
    pagos = filas(Pago)
    movimientos = sorted(filas(MovimientoCuenta), key=lambda m: m.id_movimiento)
    estados = filas(EstadoCuenta)
    detalles_estado = filas(EstadoCuentaDetalle)
    por_venta = {v.id_venta: v for v in operaciones}
    por_obligacion = {o.id_obligacion: o for o in obligaciones}
    pendientes = [o for o in obligaciones if o.estado != "PAGADA"]
    assert ventas.credito_utilizado(sesion, id_negocio, id_cliente) == sum(
        (o.amortizacion for o in pendientes), CERO), "crédito utilizado"

    for venta in operaciones:
        obs = [o for o in obligaciones if o.id_venta == venta.id_venta]
        assert obs, ("venta sin obligaciones", venta.id_venta)
        assert sum((o.amortizacion for o in obs), CERO) == venta.monto_financiado
        if venta.modalidad_financiamiento == "UNICO":
            assert venta.monto_financiado == venta.monto_venta
        detalles = list(sesion.scalars(select(DetalleVenta).where(
            DetalleVenta.id_negocio == id_negocio, DetalleVenta.id_venta == venta.id_venta)))
        assert sum((d.subtotal for d in detalles), CERO) == venta.monto_venta
        cargos = [m for m in movimientos if m.id_venta == venta.id_venta]
        assert [m.monto for m in cargos if m.tipo_movimiento == "VENTA"] == [venta.monto_venta]
        interes = sum((o.monto_total for o in obs), CERO) - venta.monto_venta
        assert interes >= CERO
        assert [m.monto for m in cargos if m.tipo_movimiento == "INTERES_COMP"] == (
            [interes] if interes else [])
        assert venta.estado in {"CANCELADA", "VIGENTE"}
        assert (venta.estado == "CANCELADA") == all(o.estado == "PAGADA" for o in obs)

    assert Counter(p.id_obligacion for p in pagos) == Counter(
        o.id_obligacion for o in obligaciones if o.estado == "PAGADA")
    moras_esperadas = Counter()
    for pago in pagos:
        obligacion = por_obligacion[pago.id_obligacion]
        mora = pago.monto_interes_moratorio
        aplicado = mora + pago.monto_interes_compensatorio + pago.monto_capital
        assert pago.monto_pagado == aplicado + pago.excedente
        assert pago.monto_capital == obligacion.amortizacion
        assert pago.monto_interes_compensatorio == obligacion.interes_compensatorio
        assert mora == obligacion.interes_moratorio
        abonos = [m for m in movimientos if m.id_pago == pago.id_pago]
        assert len(abonos) == 1
        abono = abonos[0]
        assert (abono.tipo_movimiento, abono.monto) == ("PAGO", aplicado)
        if mora > CERO:
            # No hay id_pago en el cargo de mora. El bloqueo del cliente y el
            # flush del servicio lo sitúan inmediatamente antes de su abono.
            posicion = movimientos.index(abono)
            assert posicion > 0
            cargo = movimientos[posicion - 1]
            assert (cargo.tipo_movimiento, cargo.id_venta, cargo.monto) == (
                "INTERES_MORA", obligacion.id_venta, mora)
            moras_esperadas[(obligacion.id_venta, mora)] += 1
    assert Counter((m.id_venta, m.monto) for m in movimientos if m.tipo_movimiento == "INTERES_MORA") == moras_esperadas
    assert Counter(m.id_pago for m in movimientos if m.tipo_movimiento == "PAGO") == Counter(p.id_pago for p in pagos)

    saldo = CERO
    for movimiento in movimientos:
        assert movimiento.tipo_movimiento in {"VENTA", "INTERES_COMP", "INTERES_MORA", "PAGO"}
        saldo += -movimiento.monto if movimiento.tipo_movimiento == "PAGO" else movimiento.monto
        assert movimiento.saldo_resultante == saldo, ("cadena de saldos", movimiento.id_movimiento)
    assert saldo == sum((o.monto_total for o in pendientes), CERO), "saldo final"

    for estado in estados:
        detalles = sorted((d for d in detalles_estado if d.id_estado_cuenta == estado.id_estado_cuenta),
                          key=lambda d: d.orden)
        assert detalles, ("estado vacío", estado.id_estado_cuenta)
        assert [d.orden for d in detalles] == list(range(1, len(detalles) + 1))
        # Enunciado §6 (AUD-03): compras por fecha y hora de la venta, con desempate estable.
        claves = [(por_venta[por_obligacion[d.id_obligacion].id_venta].fecha_hora_venta,
                   por_obligacion[d.id_obligacion].id_venta, por_obligacion[d.id_obligacion].numero_cuota)
                  for d in detalles]
        assert claves == sorted(claves), ("orden cronológico de compras", estado.id_estado_cuenta)
        for detalle in detalles:
            assert detalle.fecha_vencimiento == por_obligacion[detalle.id_obligacion].fecha_vencimiento
            assert detalle.total == detalle.capital + detalle.interes_compensatorio + detalle.interes_moratorio
        for total, campo in (("total_capital", "capital"), ("total_compensatorio", "interes_compensatorio"),
                             ("total_moratorio", "interes_moratorio"), ("total_pagar", "total")):
            assert getattr(estado, total) == sum((getattr(d, campo) for d in detalles), CERO)
        assert estado.total_pagar == estado.total_capital + estado.total_compensatorio + estado.total_moratorio
