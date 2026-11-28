"""Cortes idempotentes y fotografías inalterables de la deuda (HU-14 a HU-16)."""

from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.contexto import Contexto
from app.api.errores import ErrorApi, no_encontrado
from app.db.modelos import (Cliente, CondicionCredito, EstadoCuenta, EstadoCuentaDetalle, MovimientoCuenta, Negocio,
                             ObligacionPago, Pago, Venta)
from app.finanzas.fechas import determinar_ciclo, fecha_hora_corte
from app.finanzas.redondeo import CERO, en_contexto_calculo, redondear_monto
from app.tiempo import a_hora_local, a_instante

from . import pagos
from .auditoria import denegar_con_auditoria, registrar

RESTRICCION_CORTE = "uq_estado_cuenta_id_cliente_fecha_corte"


def _historia_incompleta(mensaje: str) -> None:
    raise ErrorApi(409, "HISTORIA_CORTE_INCONSISTENTE", mensaje)


def _ciclos(venta: Venta, condicion: CondicionCredito, zona: str, referencia: datetime):
    """Calendario original de la operación, desde su primer corte asignado.

    No depende de la condición vigente ni de sus fechas de registro: la venta
    conserva explícitamente la versión, el instante de corte y el vencimiento.
    Un cambio de zona incompatible con esos datos requiere revisión, no una
    conversión retroactiva silenciosa.
    """
    primero = a_hora_local(venta.fecha_corte_ciclo, zona)
    esperado = fecha_hora_corte(primero.year, primero.month, condicion.dia_corte, condicion.hora_corte)
    ciclo = determinar_ciclo(primero, condicion.dia_corte, condicion.hora_corte, condicion.dia_pago)
    if (primero != esperado or ciclo.fecha_pago != venta.fecha_pago_ciclo
            or venta.fecha_hora_venta > venta.fecha_corte_ciclo):
        _historia_incompleta("El calendario original de una venta es incompatible con su zona o condición.")
    indice = primero.year * 12 + primero.month - 1
    fin = a_hora_local(referencia, zona)
    while indice <= fin.year * 12 + fin.month - 1:
        anio, mes = divmod(indice, 12)
        local = fecha_hora_corte(anio, mes + 1, condicion.dia_corte, condicion.hora_corte)
        corte = a_instante(local, zona)
        if corte > referencia:
            break
        fecha_pago = determinar_ciclo(local, condicion.dia_corte, condicion.hora_corte,
                                      condicion.dia_pago).fecha_pago
        yield corte, fecha_pago, condicion.moneda
        indice += 1


@en_contexto_calculo
def generar(sesion: Session, instante_referencia_utc: datetime, id_negocio: int | None = None,
            id_usuario_actor: int | None = None, request: Request | None = None) -> dict:
    """Recupera los ciclos vencidos de cada calendario original de venta.

    Ventas y pagos se comparan con el instante completo del corte (UTC); la
    mora se calcula a su fecha local con la tasa original. Los importes actuales
    de mora y el estado PAGADA no sustituyen al historial de pagos. Cada ciclo
    sin deuda se cuenta pero no genera una fotografía vacía. Los contadores
    resumen ciclos, no clientes. Los estados existentes nunca se reescriben.
    """
    if instante_referencia_utc.tzinfo is None or instante_referencia_utc.utcoffset() is None:
        raise ValueError("se esperaba un instante con zona horaria")
    referencia = instante_referencia_utc.astimezone(timezone.utc)
    resumen = {"generados": [], "existentes": 0, "sin_deuda": 0}
    consulta = select(Negocio).where(Negocio.estado == "ACTIVO").order_by(Negocio.id_negocio)
    if id_negocio is not None:
        consulta = consulta.where(Negocio.id_negocio == id_negocio)
    for negocio in sesion.scalars(consulta):
        fichas = sesion.scalars(select(Cliente).where(
            Cliente.id_negocio == negocio.id_negocio, Cliente.estado_cliente == "ACTIVO",
        ).order_by(Cliente.id_cliente)).all()
        for ficha in fichas:
            # Mismo cerrojo y orden que ventas, pagos y cambios de condición.
            sesion.refresh(ficha, with_for_update=True)
            if ficha.estado_cliente != "ACTIVO":
                continue
            obligaciones = sesion.scalars(select(ObligacionPago).join(
                Venta, ObligacionPago.id_venta == Venta.id_venta).where(
                    ObligacionPago.id_negocio == negocio.id_negocio,
                    ObligacionPago.id_cliente == ficha.id_cliente, Venta.fecha_hora_venta <= referencia,
                # Enunciado §6 (AUD-03): compras en orden cronológico de la venta; desempate estable por venta,
                # cuota y obligación. Los estados ya emitidos conservan el orden con el que se emitieron.
                ).order_by(Venta.fecha_hora_venta, Venta.id_venta,
                           ObligacionPago.numero_cuota, ObligacionPago.id_obligacion)
                .options(joinedload(ObligacionPago.venta), joinedload(ObligacionPago.pago))
                .execution_options(populate_existing=True)).all()
            ciclos = {}
            por_venta = {o.id_venta: o.venta for o in obligaciones}
            for venta in por_venta.values():
                cond = sesion.get(CondicionCredito, venta.id_condicion)
                if cond is None:
                    _historia_incompleta("Falta la condición original de una venta.")
                for clave in _ciclos(venta, cond, negocio.zona_horaria, referencia):
                    ciclos.setdefault(clave, set()).add(venta.id_venta)
            hoy = a_hora_local(referencia, negocio.zona_horaria).date()
            for obligacion in obligaciones:
                if (obligacion.estado == "PAGADA") != (obligacion.pago is not None):
                    _historia_incompleta("El estado de una obligación no coincide con su registro de pago.")
                if obligacion.pago is not None and obligacion.pago.fecha_pago < obligacion.venta.fecha_hora_venta:
                    _historia_incompleta("Un pago figura antes de la venta que cancela.")
                if obligacion.pago is None and obligacion.fecha_vencimiento < hoy:
                    obligacion.estado = "VENCIDA"
            # Orden cronológico para recuperar todos los ciclos omitidos.
            for (corte, fecha_pago, moneda), ventas_ciclo in sorted(ciclos.items()):
                existente = sesion.scalar(select(EstadoCuenta.id_estado_cuenta).where(
                    EstadoCuenta.id_negocio == negocio.id_negocio,
                    EstadoCuenta.id_cliente == ficha.id_cliente, EstadoCuenta.fecha_corte == corte,
                    EstadoCuenta.fecha_pago == fecha_pago,
                    (EstadoCuenta.moneda == moneda) | EstadoCuenta.moneda.is_(None)))
                if existente is not None:
                    resumen["existentes"] += 1
                    continue
                elegibles = [o for o in obligaciones if o.id_venta in ventas_ciclo
                             and o.venta.fecha_hora_venta <= corte and o.fecha_vencimiento <= fecha_pago
                             and (o.pago is None or o.pago.fecha_pago > corte)]
                if not elegibles:
                    resumen["sin_deuda"] += 1
                    continue
                corte_local = a_hora_local(corte, negocio.zona_horaria)
                liquidaciones = [pagos._liquidar(sesion, o, corte_local.date()) for o in elegibles]
                totales = {
                    "total_capital": redondear_monto(sum((l.capital for l in liquidaciones), CERO)),
                    "total_compensatorio": redondear_monto(sum((l.interes_compensatorio for l in liquidaciones), CERO)),
                    "total_moratorio": redondear_monto(sum((l.interes_moratorio for l in liquidaciones), CERO)),
                    "total_pagar": redondear_monto(sum((l.total_exigible for l in liquidaciones), CERO)),
                }
                _insertar(sesion, negocio, ficha, corte, fecha_pago, moneda, referencia,
                          elegibles, liquidaciones, totales, resumen, id_usuario_actor, request)
    sesion.flush()
    return resumen


def _insertar(sesion, negocio, ficha, corte, fecha_pago, moneda, referencia,
              elegibles, liquidaciones, totales, resumen, id_usuario_actor, request):
    try:
        # La UNIQUE es la última barrera. Su fallo no revierte otros clientes.
        with sesion.begin_nested():
            estado = EstadoCuenta(id_negocio=negocio.id_negocio, id_cliente=ficha.id_cliente,
                                  fecha_corte=corte, fecha_pago=fecha_pago, moneda=moneda,
                                  fecha_generacion=referencia, **totales)
            sesion.add(estado)
            sesion.flush()
            for orden, (obligacion, liquidacion) in enumerate(zip(elegibles, liquidaciones), 1):
                sesion.add(EstadoCuentaDetalle(
                    id_negocio=negocio.id_negocio, id_cliente=ficha.id_cliente,
                    id_estado_cuenta=estado.id_estado_cuenta, id_obligacion=obligacion.id_obligacion,
                    orden=orden, fecha_vencimiento=obligacion.fecha_vencimiento,
                    capital=liquidacion.capital, interes_compensatorio=liquidacion.interes_compensatorio,
                    dias_mora=liquidacion.dias_mora, interes_moratorio=liquidacion.interes_moratorio,
                    total=liquidacion.total_exigible,
                ))
            registrar(sesion, request, id_usuario_actor, "CORTE", "estado_cuenta", estado.id_estado_cuenta,
                      negocio.id_negocio, {"id_cliente": ficha.id_cliente, "fecha_corte": corte,
                                          "fecha_pago": fecha_pago,
                                          "obligaciones": [o.id_obligacion for o in elegibles],
                                          "totales": totales})
            sesion.flush()
    except IntegrityError as exc:
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) != RESTRICCION_CORTE:
            raise
        resumen["existentes"] += 1
    else:
        resumen["generados"].append(estado.id_estado_cuenta)


def historial(sesion: Session, ficha: Cliente) -> list[EstadoCuenta]:
    return list(sesion.scalars(select(EstadoCuenta).where(
        EstadoCuenta.id_negocio == ficha.id_negocio, EstadoCuenta.id_cliente == ficha.id_cliente,
    ).order_by(EstadoCuenta.fecha_corte.desc(), EstadoCuenta.id_estado_cuenta.desc())))


def obtener_propio(sesion: Session, request: Request, ctx: Contexto, id_estado_cuenta: int) -> EstadoCuenta:
    estado = sesion.scalars(select(EstadoCuenta).where(
        EstadoCuenta.id_estado_cuenta == id_estado_cuenta,
        EstadoCuenta.id_negocio == ctx.negocio.id_negocio)).one_or_none()
    if estado is not None:
        return estado
    if sesion.get(EstadoCuenta, id_estado_cuenta) is not None:
        denegar_con_auditoria(sesion, request, ctx, "RECURSO_DE_OTRO_NEGOCIO",
                              {"entidad": "estado_cuenta", "id_registro": id_estado_cuenta},
                              no_encontrado("estado de cuenta"))
    raise no_encontrado("estado de cuenta")


CAMPOS_MOVIMIENTO = tuple(c.key for c in MovimientoCuenta.__table__.columns)


def movimientos(sesion: Session, ficha: Cliente) -> list[dict]:
    """Movimientos de la cuenta con la moneda de SU operación (AUD-01).

    La moneda no se guarda en el movimiento: se resuelve sin ambigüedad por la condición con la que se
    pactó la venta (directa, o pago → obligación → venta). Así una cuenta que cambió de moneda conserva
    la moneda histórica de cada cargo y abono; no hay conversión ni se reescriben importes.
    """
    id_venta = func.coalesce(MovimientoCuenta.id_venta, ObligacionPago.id_venta)
    filas = sesion.execute(
        select(MovimientoCuenta, CondicionCredito.moneda)
        .outerjoin(Pago, Pago.id_pago == MovimientoCuenta.id_pago)
        .outerjoin(ObligacionPago, ObligacionPago.id_obligacion == Pago.id_obligacion)
        .outerjoin(Venta, Venta.id_venta == id_venta)
        .outerjoin(CondicionCredito, CondicionCredito.id_condicion == Venta.id_condicion)
        .where(MovimientoCuenta.id_negocio == ficha.id_negocio, MovimientoCuenta.id_cliente == ficha.id_cliente)
        .order_by(MovimientoCuenta.fecha, MovimientoCuenta.id_movimiento)).all()
    return [{**{k: getattr(m, k) for k in CAMPOS_MOVIMIENTO}, "moneda": moneda} for m, moneda in filas]
