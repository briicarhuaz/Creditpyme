"""Cliente: consulta de sus cuentas y de su condición de crédito vigente.

El cliente ve solo sus fichas (con acceso al portal habilitado en negocios activos),
estén o no habilitadas para comprar (``estado_cliente``).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.dependencias import SESION, obtener_reloj, solo_cliente
from app.api.errores import no_encontrado
from app.api.esquemas import (
    ClienteResumen, EstadoObligacion, Invitacion, SalidaCondicion, SalidaHistorialPago, SalidaObligaciones,
    SalidaEstadoCuenta, SalidaEstadoCuentaResumen, SalidaMovimiento, SalidaVenta,
)
from app.db.modelos import Cliente, EstadoCuenta, Negocio, Venta
from app.servicios import clientes, condiciones, cortes, pagos, ventas
from sqlalchemy import select
from app.servicios.auditoria import denegar_con_auditoria
from app.servicios.reloj import Reloj

router = APIRouter(prefix="/cliente", tags=["cliente"])
IdRegistro = Annotated[int, Path(gt=0, le=2**63 - 1)]


@router.get("/ventas", response_model=list[SalidaVenta], summary="Ventas y cronogramas de las cuentas propias")
def mis_ventas(id_negocio: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
               ctx: Contexto = Depends(solo_cliente), sesion: Session = SESION,
               reloj: Reloj = Depends(obtener_reloj)):
    cuentas = pagos.cuentas_propias(ctx, id_negocio)
    filas = sesion.scalars(select(Venta).where(Venta.id_cliente.in_([c.id_cliente for c in cuentas]))
                           .order_by(Venta.id_venta.desc()))
    cache: dict = {}
    return [ventas.presentar(sesion, v, cache=cache, reloj=reloj) for v in filas]


@router.get("/ventas/{id_venta}", response_model=SalidaVenta, summary="Cronograma de una venta propia")
def mi_venta(id_venta: IdRegistro, request: Request, ctx: Contexto = Depends(solo_cliente), sesion: Session = SESION,
             reloj: Reloj = Depends(obtener_reloj)):
    venta = sesion.get(Venta, id_venta)
    if venta is not None and any(c.id_cliente == venta.id_cliente and c.id_negocio == venta.id_negocio
                                 for c in ctx.cuentas_cliente):
        return ventas.presentar(sesion, venta, reloj=reloj)
    if venta is not None:
        denegar_con_auditoria(sesion, request, ctx, "VENTA_DE_OTRO_CLIENTE", {"id_venta": id_venta},
                              no_encontrado("venta"))
    raise no_encontrado("venta")


@router.get("/estados-cuenta", response_model=list[SalidaEstadoCuentaResumen], summary="Estados de cuenta propios")
def mis_estados_cuenta(id_negocio: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
                       ctx: Contexto = Depends(solo_cliente), sesion: Session = SESION):
    filas = [estado for ficha in pagos.cuentas_propias(ctx, id_negocio) for estado in cortes.historial(sesion, ficha)]
    return sorted(filas, key=lambda e: (e.fecha_corte, e.id_estado_cuenta), reverse=True)


@router.get("/estados-cuenta/{id_estado_cuenta}", response_model=SalidaEstadoCuenta,
            summary="Estado de cuenta propio con su detalle al corte")
def mi_estado_cuenta(id_estado_cuenta: IdRegistro,
                     id_negocio: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
                     ctx: Contexto = Depends(solo_cliente), sesion: Session = SESION):
    cuentas = pagos.cuentas_propias(ctx, id_negocio)
    estado = sesion.get(EstadoCuenta, id_estado_cuenta)
    if estado is not None and any((c.id_negocio, c.id_cliente) == (estado.id_negocio, estado.id_cliente)
                                  for c in cuentas):
        return estado
    raise no_encontrado("estado de cuenta")


@router.get("/movimientos", response_model=list[SalidaMovimiento], summary="Cuenta corriente de las cuentas propias")
def mis_movimientos(id_negocio: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
                     ctx: Contexto = Depends(solo_cliente), sesion: Session = SESION):
    filas = [m for ficha in pagos.cuentas_propias(ctx, id_negocio) for m in cortes.movimientos(sesion, ficha)]
    return sorted(filas, key=lambda m: (m["fecha"], m["id_movimiento"]))


@router.get("/obligaciones", response_model=list[SalidaObligaciones],
            summary="Obligaciones propias agrupadas por cuenta y negocio")
def mis_obligaciones(id_negocio: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
                     estado: EstadoObligacion | None = None, ctx: Contexto = Depends(solo_cliente),
                     sesion: Session = SESION, reloj: Reloj = Depends(obtener_reloj)):
    return [pagos.listar_obligaciones(sesion, ficha, sesion.get(Negocio, ficha.id_negocio), reloj, estado)
            for ficha in pagos.cuentas_propias(ctx, id_negocio)]


@router.get("/pagos", response_model=list[SalidaHistorialPago], summary="Historial de pagos propios")
def mis_pagos(id_negocio: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
              ctx: Contexto = Depends(solo_cliente), sesion: Session = SESION):
    filas = [pago for ficha in pagos.cuentas_propias(ctx, id_negocio)
             for pago in pagos.historial(sesion, ficha, sesion.get(Negocio, ficha.id_negocio))]
    return sorted(filas, key=lambda p: (p["fecha_pago"], p["id_pago"]))


def _cuenta_propia(sesion: Session, request: Request, ctx: Contexto, id_cliente: int) -> Cliente:
    for cuenta in ctx.cuentas_cliente:
        if cuenta.id_cliente == id_cliente:
            return cuenta
    if sesion.get(Cliente, id_cliente) is not None:  # existe, pero no es suya
        denegar_con_auditoria(sesion, request, ctx, "RECURSO_DE_OTRO_CLIENTE",
                              {"entidad": "cliente", "id_registro": id_cliente}, no_encontrado("cliente"))
    raise no_encontrado("cliente")


@router.get("/cuentas", response_model=list[ClienteResumen], summary="Cuentas de crédito propias")
def mis_cuentas(ctx: Contexto = Depends(solo_cliente)):
    return list(ctx.cuentas_cliente)


@router.get("/cuentas/{id_cliente}", response_model=ClienteResumen, summary="Una cuenta de crédito propia")
def mi_cuenta(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_cliente),
              sesion: Session = SESION):
    return _cuenta_propia(sesion, request, ctx, id_cliente)


@router.get("/cuentas/{id_cliente}/condicion", response_model=SalidaCondicion,
            summary="Condición de crédito vigente de una cuenta propia")
def mi_condicion(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_cliente),
                 sesion: Session = SESION):
    vigente = condiciones.vigente(sesion, _cuenta_propia(sesion, request, ctx, id_cliente))
    if vigente is None:
        raise no_encontrado("condición de crédito vigente")
    return vigente


# ---------------- Invitaciones de otros negocios ----------------

@router.get("/invitaciones", response_model=list[Invitacion], summary="Invitaciones pendientes de otros negocios")
def mis_invitaciones(ctx: Contexto = Depends(solo_cliente), sesion: Session = SESION):
    return [Invitacion(id_cliente=f.id_cliente, id_negocio=f.id_negocio, nombres=f.nombres,
                       negocio=clientes.nombre_negocio(sesion, f.id_negocio)) for f in ctx.invitaciones]


@router.post("/invitaciones/{id_cliente}/aceptar", response_model=ClienteResumen,
             summary="Aceptar la vinculación de una ficha de otro negocio")
def aceptar_invitacion(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_cliente),
                       sesion: Session = SESION):
    return clientes.responder_invitacion(sesion, request, ctx, id_cliente, aceptar=True)


@router.post("/invitaciones/{id_cliente}/rechazar", response_model=ClienteResumen,
             summary="Rechazar la vinculación")
def rechazar_invitacion(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_cliente),
                        sesion: Session = SESION):
    return clientes.responder_invitacion(sesion, request, ctx, id_cliente, aceptar=False)
