"""Obligaciones y pagos totales: motor del Hito 1 y persistencia atómica."""

from datetime import date, timezone
from decimal import Decimal
from typing import NoReturn

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.errores import ErrorApi, no_encontrado
from app.db.base import MONTO_MAXIMO
from app.db.modelos import Cliente, CondicionCredito, MovimientoCuenta, Negocio, ObligacionPago, Pago
from app.finanzas.errores import PagoRechazado
from app.finanzas.pagos import Liquidacion, Obligacion, imputar_pago, liquidar_obligacion
from app.tiempo import a_hora_local

from . import clientes, condiciones, ventas
from .auditoria import denegar_con_auditoria, registrar
from .reloj import Reloj

CERO = Decimal("0.00")
CAMPOS_PAGO = (
    "id_pago", "id_obligacion", "fecha_pago", "medio_pago", "monto_pagado",
    "monto_interes_moratorio", "monto_interes_compensatorio", "monto_capital", "excedente",
)
CAMPOS_OBLIGACION = (
    "id_obligacion", "id_venta", "tipo_obligacion", "numero_cuota", "fecha_vencimiento",
    "amortizacion", "interes_compensatorio", "monto_total",
)


def obtener_propia(sesion: Session, request: Request, ctx: Contexto, id_obligacion: int) -> ObligacionPago:
    obligacion = sesion.scalars(select(ObligacionPago).where(
        ObligacionPago.id_obligacion == id_obligacion,
        ObligacionPago.id_negocio == ctx.negocio.id_negocio)).one_or_none()
    if obligacion is not None:
        return obligacion
    if sesion.get(ObligacionPago, id_obligacion) is not None:
        denegar_con_auditoria(sesion, request, ctx, "RECURSO_DE_OTRO_NEGOCIO",
                              {"entidad": "obligacion_pago", "id_registro": id_obligacion},
                              no_encontrado("obligación"))
    raise no_encontrado("obligación")


def _liquidar(sesion: Session, obligacion: ObligacionPago, hoy: date) -> Liquidacion:
    # La tasa pertenece a la versión usada al vender, aunque hoy exista otra condición.
    cond = sesion.get(CondicionCredito, obligacion.venta.id_condicion)
    return liquidar_obligacion(
        Obligacion(obligacion.amortizacion, obligacion.interes_compensatorio, obligacion.fecha_vencimiento),
        hoy, ventas.condicion_del_motor(cond).tasa_moratoria,
    )


def presentar_pago(pago: Pago) -> dict:
    return {campo: getattr(pago, campo) for campo in CAMPOS_PAGO}


def presentar_obligacion(sesion: Session, obligacion: ObligacionPago, hoy: date) -> dict:
    pagada = obligacion.estado == "PAGADA"
    vencida = obligacion.fecha_vencimiento < hoy
    liquidacion = None if pagada else _liquidar(sesion, obligacion, hoy)
    return {
        **{campo: getattr(obligacion, campo) for campo in CAMPOS_OBLIGACION},
        # La consulta deriva el estado a hoy sin escribir sobre el cronograma.
        "estado": "PAGADA" if pagada else "VENCIDA" if vencida else "PENDIENTE",
        "vencida": vencida,
        "dias_mora": obligacion.dias_mora if pagada else liquidacion.dias_mora,
        "interes_moratorio": obligacion.interes_moratorio if pagada else liquidacion.interes_moratorio,
        "total_exigible": CERO if pagada else liquidacion.total_exigible,
        "pago": presentar_pago(obligacion.pago) if obligacion.pago is not None else None,
    }


def _credito(sesion: Session, ficha: Cliente) -> dict:
    usado = ventas.credito_utilizado(sesion, ficha.id_negocio, ficha.id_cliente)
    cond = condiciones.vigente(sesion, ficha)
    # Una ficha sin condición vigente puede consultarse; su disponible no está definido.
    return {"credito_utilizado": usado,
            "credito_disponible": cond.limite_credito - usado if cond is not None else None,
            # AUD-02: la línea y el disponible se expresan en la moneda de la condición vigente.
            "moneda_cuenta": cond.moneda if cond is not None else None}


def listar_obligaciones(sesion: Session, ficha: Cliente, negocio: Negocio, reloj: Reloj,
                        estado: str | None = None) -> dict:
    hoy = a_hora_local(reloj.ahora(), negocio.zona_horaria).date()
    consulta = select(ObligacionPago).where(
        ObligacionPago.id_negocio == ficha.id_negocio, ObligacionPago.id_cliente == ficha.id_cliente,
    ).order_by(ObligacionPago.fecha_vencimiento, ObligacionPago.id_venta, ObligacionPago.numero_cuota)
    filas = [presentar_obligacion(sesion, o, hoy) for o in sesion.scalars(consulta)]
    pendientes = [o for o in filas if o["estado"] != "PAGADA"]
    # Los totales cubren toda la deuda pendiente, independientemente del filtro de visualización.
    totales = {
        "capital": sum((o["amortizacion"] for o in pendientes), CERO),
        "compensatorio": sum((o["interes_compensatorio"] for o in pendientes), CERO),
        "moratorio": sum((o["interes_moratorio"] for o in pendientes), CERO),
        "total_exigible": sum((o["total_exigible"] for o in pendientes), CERO),
        "exigible_a_la_fecha": sum((o["total_exigible"] for o in pendientes if o["fecha_vencimiento"] <= hoy), CERO),
        "por_vencer": sum((o["total_exigible"] for o in pendientes if o["fecha_vencimiento"] > hoy), CERO),
    }
    return {"id_cliente": ficha.id_cliente, "id_negocio": negocio.id_negocio,
            "nombre_comercial": negocio.nombre_comercial, "fecha_liquidacion": hoy,
            "obligaciones": [o for o in filas if o["estado"] == estado] if estado else pendientes,
            "totales": totales, **_credito(sesion, ficha)}


def historial(sesion: Session, ficha: Cliente, negocio: Negocio) -> list[dict]:
    consulta = select(Pago).where(Pago.id_negocio == ficha.id_negocio, Pago.id_cliente == ficha.id_cliente
                                 ).order_by(Pago.fecha_pago, Pago.id_pago)
    return [{**presentar_pago(p), "id_venta": p.obligacion.id_venta,
             "numero_cuota": p.obligacion.numero_cuota, "id_negocio": negocio.id_negocio,
             "nombre_comercial": negocio.nombre_comercial} for p in sesion.scalars(consulta)]


def cuentas_propias(ctx: Contexto, id_negocio: int | None) -> tuple[Cliente, ...]:
    if id_negocio is None:
        return ctx.cuentas_cliente
    cuentas = tuple(c for c in ctx.cuentas_cliente if c.id_negocio == id_negocio)
    if not cuentas:
        raise no_encontrado("negocio")
    return cuentas


def _rechazar(sesion: Session, request: Request, ctx: Contexto, obligacion: ObligacionPago,
              motivo: str, entregado: Decimal, exigible: Decimal | None = None) -> NoReturn:
    actor, negocio = ctx.usuario.id_usuario, ctx.negocio.id_negocio
    detalle = {"motivo": motivo, "id_obligacion": obligacion.id_obligacion,
               "id_cliente": obligacion.id_cliente, "monto_entregado": entregado}
    if exigible is not None:
        detalle["total_exigible"] = exigible
    sesion.rollback()
    registrar(sesion, request, actor, "PAGO_RECHAZADO", "pago", id_negocio=negocio, detalle=detalle)
    sesion.commit()
    mensaje = motivo
    if exigible is not None:
        mensaje += f" (exigible {exigible}, entregado {entregado})"
    raise ErrorApi(409, "PAGO_RECHAZADO", mensaje)


def crear(sesion: Session, request: Request, ctx: Contexto, id_obligacion: int, datos: dict,
          reloj: Reloj) -> dict:
    obligacion = obtener_propia(sesion, request, ctx, id_obligacion)
    ficha = clientes.obtener_propio(sesion, request, ctx, obligacion.id_cliente)
    # Mismo cerrojo que ventas y condiciones: protege saldo, crédito y cancelación
    # de la venta incluso al pagar simultáneamente obligaciones diferentes del cliente.
    sesion.flush()
    sesion.refresh(ficha, with_for_update=True)
    sesion.flush()
    sesion.refresh(obligacion, with_for_update=True)
    entregado = datos["monto_entregado"]
    if obligacion.estado == "PAGADA":
        _rechazar(sesion, request, ctx, obligacion, "OBLIGACION_YA_PAGADA", entregado)
    instante = reloj.ahora().astimezone(timezone.utc)
    hoy = a_hora_local(instante, ctx.negocio.zona_horaria).date()
    liquidacion = _liquidar(sesion, obligacion, hoy)
    try:
        imputacion = imputar_pago(liquidacion, entregado)
    except PagoRechazado:
        _rechazar(sesion, request, ctx, obligacion, "PAGO_PARCIAL", entregado, liquidacion.total_exigible)
    pago = Pago(
        id_negocio=ficha.id_negocio, id_cliente=ficha.id_cliente, id_obligacion=obligacion.id_obligacion,
        fecha_pago=instante, medio_pago=datos["medio_pago"], monto_pagado=imputacion.monto_entregado,
        monto_interes_moratorio=imputacion.a_interes_moratorio,
        monto_interes_compensatorio=imputacion.a_interes_compensatorio,
        monto_capital=imputacion.a_capital, excedente=imputacion.excedente,
    )
    sesion.add(pago)
    try:
        sesion.flush()
    except IntegrityError as exc:
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) != "uq_pago_id_obligacion":
            raise
        # La restricción única sigue siendo la última barrera ante un escritor externo.
        # rollback antes de leer atributos de la sesión que acaba de fallar.
        sesion.rollback()
        _rechazar(sesion, request, ctx, obligacion, "OBLIGACION_YA_PAGADA", entregado,
                  liquidacion.total_exigible)
    obligacion.estado = "PAGADA"
    obligacion.dias_mora = liquidacion.dias_mora
    obligacion.interes_moratorio = liquidacion.interes_moratorio
    saldo = sesion.scalar(select(MovimientoCuenta.saldo_resultante).where(
        MovimientoCuenta.id_negocio == ficha.id_negocio, MovimientoCuenta.id_cliente == ficha.id_cliente,
    ).order_by(MovimientoCuenta.id_movimiento.desc()).limit(1)) or CERO
    if saldo + liquidacion.interes_moratorio > MONTO_MAXIMO:
        # AUD-05: el saldo con la mora no cabe en NUMERIC(12,2); se informa en lugar de un error interno.
        raise ErrorApi(409, "MONTO_FUERA_DE_RANGO",
                       "El saldo de la cuenta con la mora supera el máximo que el sistema puede registrar.")
    if liquidacion.interes_moratorio > CERO:
        saldo += liquidacion.interes_moratorio
        sesion.add(MovimientoCuenta(
            id_negocio=ficha.id_negocio, id_cliente=ficha.id_cliente, id_venta=obligacion.id_venta,
            tipo_movimiento="INTERES_MORA", fecha=instante, monto=liquidacion.interes_moratorio,
            saldo_resultante=saldo,
        ))
        sesion.flush()  # fija el orden: cargo de mora antes del abono
    sesion.add(MovimientoCuenta(
        id_negocio=ficha.id_negocio, id_cliente=ficha.id_cliente, id_pago=pago.id_pago,
        tipo_movimiento="PAGO", fecha=instante, monto=imputacion.monto_aplicado,
        saldo_resultante=saldo - imputacion.monto_aplicado,
    ))
    sesion.flush()
    venta = obligacion.venta
    pendiente = sesion.scalar(select(ObligacionPago.id_obligacion).where(
        ObligacionPago.id_venta == venta.id_venta, ObligacionPago.estado != "PAGADA").limit(1))
    if pendiente is None:
        # CANCELADA significa deuda cancelada: todas las obligaciones fueron pagadas.
        venta.estado = "CANCELADA"
    registrar(sesion, request, ctx.usuario.id_usuario, "PAGO", "pago", pago.id_pago, ficha.id_negocio, {
        "id_obligacion": obligacion.id_obligacion, "id_venta": venta.id_venta, "id_cliente": ficha.id_cliente,
        "fecha_pago_real": hoy, "dias_mora": liquidacion.dias_mora,
        "interes_moratorio": liquidacion.interes_moratorio,
        "interes_compensatorio": liquidacion.interes_compensatorio, "capital": liquidacion.capital,
        "total_exigible": liquidacion.total_exigible, "monto_entregado": imputacion.monto_entregado,
        "excedente": imputacion.excedente, "medio_pago": pago.medio_pago,
    })
    sesion.flush()
    return {**presentar_pago(pago), "dias_mora": liquidacion.dias_mora,
            "total_exigible": liquidacion.total_exigible, "estado_obligacion": obligacion.estado,
            "estado_venta": venta.estado, **_credito(sesion, ficha)}
