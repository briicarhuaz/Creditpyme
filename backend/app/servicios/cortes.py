"""Cortes idempotentes y fotografías inalterables de la deuda (HU-14 a HU-16)."""

from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.errores import no_encontrado
from app.db.modelos import Cliente, EstadoCuenta, EstadoCuentaDetalle, MovimientoCuenta, Negocio, ObligacionPago, Venta
from app.finanzas.fechas import determinar_ciclo, fecha_hora_corte
from app.finanzas.redondeo import CERO, en_contexto_calculo, redondear_monto
from app.tiempo import a_hora_local, a_instante

from . import condiciones, pagos
from .auditoria import denegar_con_auditoria, registrar

RESTRICCION_CORTE = "uq_estado_cuenta_id_cliente_fecha_corte"


def _ultimo_corte(local: datetime, condicion) -> datetime:
    corte = fecha_hora_corte(local.year, local.month, condicion.dia_corte, condicion.hora_corte)
    if corte > local:
        anterior = local.replace(day=1) - timedelta(days=1)
        corte = fecha_hora_corte(anterior.year, anterior.month, condicion.dia_corte, condicion.hora_corte)
    return corte


@en_contexto_calculo
def generar(sesion: Session, instante_referencia_utc: datetime, id_negocio: int | None = None,
            id_usuario_actor: int | None = None, request: Request | None = None) -> dict:
    """Genera solo el último corte vencido por cliente, en la transacción del llamador.

    Sin obligaciones elegibles no se inserta un estado vacío: se cuenta como
    ``sin_deuda``. No se reconstruyen todos los meses omitidos. Los importes
    reflejan la deuda aún no pagada al ejecutar, liquidada a la fecha del corte.
    El corte no carga mora en movimientos: T2 la registra al cobrarla.
    """
    if instante_referencia_utc.tzinfo is None or instante_referencia_utc.utcoffset() is None:
        raise ValueError("se esperaba un instante con zona horaria")
    referencia = instante_referencia_utc.astimezone(timezone.utc)
    resumen = {"generados": [], "existentes": 0, "sin_deuda": 0}
    consulta = select(Negocio).where(Negocio.estado == "ACTIVO").order_by(Negocio.id_negocio)
    if id_negocio is not None:
        consulta = consulta.where(Negocio.id_negocio == id_negocio)
    for negocio in sesion.scalars(consulta):
        local = a_hora_local(referencia, negocio.zona_horaria)
        fichas = sesion.scalars(select(Cliente).where(
            Cliente.id_negocio == negocio.id_negocio, Cliente.estado_cliente == "ACTIVO",
        ).order_by(Cliente.id_cliente)).all()
        for ficha in fichas:
            # Mismo cerrojo y orden que ventas, pagos y cambios de condición.
            sesion.refresh(ficha, with_for_update=True)
            if ficha.estado_cliente != "ACTIVO":
                continue
            cond = condiciones.vigente(sesion, ficha)
            if cond is None:
                continue
            corte_local = _ultimo_corte(local, cond)
            corte = a_instante(corte_local, negocio.zona_horaria)
            fecha_pago = determinar_ciclo(corte_local, cond.dia_corte, cond.hora_corte, cond.dia_pago).fecha_pago
            pendientes = sesion.scalars(select(ObligacionPago).join(
                Venta, ObligacionPago.id_venta == Venta.id_venta).where(
                    ObligacionPago.id_negocio == negocio.id_negocio,
                    ObligacionPago.id_cliente == ficha.id_cliente, ObligacionPago.estado != "PAGADA",
                ).order_by(ObligacionPago.fecha_vencimiento, Venta.fecha_hora_venta,
                           ObligacionPago.numero_cuota, ObligacionPago.id_obligacion)
                .execution_options(populate_existing=True)).all()
            for obligacion in pendientes:
                if obligacion.fecha_vencimiento < corte_local.date():
                    obligacion.estado = "VENCIDA"
            existente = sesion.scalar(select(EstadoCuenta.id_estado_cuenta).where(
                EstadoCuenta.id_cliente == ficha.id_cliente, EstadoCuenta.fecha_corte == corte))
            if existente is not None:
                resumen["existentes"] += 1
                continue
            elegibles = [o for o in pendientes if o.fecha_vencimiento <= fecha_pago]
            if not elegibles:
                resumen["sin_deuda"] += 1
                continue
            liquidaciones = [pagos._liquidar(sesion, o, corte_local.date()) for o in elegibles]
            totales = {
                "total_capital": redondear_monto(sum((l.capital for l in liquidaciones), CERO)),
                "total_compensatorio": redondear_monto(sum((l.interes_compensatorio for l in liquidaciones), CERO)),
                "total_moratorio": redondear_monto(sum((l.interes_moratorio for l in liquidaciones), CERO)),
                "total_pagar": redondear_monto(sum((l.total_exigible for l in liquidaciones), CERO)),
            }
            try:
                # La UNIQUE es la última barrera. Su fallo no revierte otros clientes.
                with sesion.begin_nested():
                    estado = EstadoCuenta(id_negocio=negocio.id_negocio, id_cliente=ficha.id_cliente,
                                          fecha_corte=corte, fecha_pago=fecha_pago,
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
    sesion.flush()
    return resumen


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


def movimientos(sesion: Session, ficha: Cliente) -> list[MovimientoCuenta]:
    return list(sesion.scalars(select(MovimientoCuenta).where(
        MovimientoCuenta.id_negocio == ficha.id_negocio, MovimientoCuenta.id_cliente == ficha.id_cliente,
    ).order_by(MovimientoCuenta.fecha, MovimientoCuenta.id_movimiento)))
