"""Cliente: consulta de sus cuentas y de su condición de crédito vigente.

El cliente ve solo sus fichas (con acceso al portal habilitado en negocios activos),
estén o no habilitadas para comprar (``estado_cliente``).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.dependencias import SESION, solo_cliente
from app.api.errores import no_encontrado
from app.api.esquemas import ClienteResumen, Invitacion, SalidaCondicion
from app.db.modelos import Cliente
from app.servicios import clientes, condiciones
from app.servicios.auditoria import denegar_con_auditoria

router = APIRouter(prefix="/cliente", tags=["cliente"])
IdRegistro = Annotated[int, Path(gt=0, le=2**63 - 1)]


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
