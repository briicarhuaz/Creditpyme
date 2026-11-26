"""Consultas de solo lectura por perfil (Fase 2B-1).

Demuestran la autorización por perfil y el aislamiento de datos; no son el
CRUD de negocios, clientes ni productos (fases siguientes).

Aislamiento: ninguna ruta acepta un identificador de negocio. El negocio del
administrador y las cuentas del cliente salen del contexto autenticado
(``app/api/contexto.py``). Si se pide un cliente que no pertenece a ese
contexto, se responde 404 sin revelar si existe en otro negocio.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.dependencias import SESION, solo_cliente, solo_negocio, solo_plataforma
from app.api.errores import no_encontrado
from app.api.esquemas import ClienteResumen, NegocioResumen
from app.db.modelos import Cliente, Negocio

# Identificadores en el dominio positivo de BIGINT: fuera de él se responde 422, nunca un error de la base.
IdRegistro = Annotated[int, Path(gt=0, le=2**63 - 1)]

plataforma = APIRouter(prefix="/plataforma", tags=["administrador de plataforma"])
negocio = APIRouter(prefix="/negocio", tags=["administrador de negocio"])
cliente = APIRouter(prefix="/cliente", tags=["cliente"])


# ---------------- Administrador de plataforma ----------------

@plataforma.get("/negocios", response_model=list[NegocioResumen], summary="Negocios afiliados")
def listar_negocios(_: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    return sesion.scalars(select(Negocio).order_by(Negocio.id_negocio)).all()


# ---------------- Administrador de negocio ----------------

@negocio.get("/actual", response_model=NegocioResumen, summary="Negocio que administra la sesión")
def negocio_actual(contexto: Contexto = Depends(solo_negocio)):
    return contexto.negocio


@negocio.get("/clientes", response_model=list[ClienteResumen], summary="Clientes del propio negocio")
def listar_clientes(contexto: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    return sesion.scalars(
        select(Cliente).where(Cliente.id_negocio == contexto.negocio.id_negocio).order_by(Cliente.id_cliente)
    ).all()


@negocio.get("/clientes/{id_cliente}", response_model=ClienteResumen, summary="Un cliente del propio negocio")
def obtener_cliente(id_cliente: IdRegistro, contexto: Contexto = Depends(solo_negocio),
                    sesion: Session = SESION):
    encontrado = sesion.scalars(
        select(Cliente).where(Cliente.id_cliente == id_cliente, Cliente.id_negocio == contexto.negocio.id_negocio)
    ).one_or_none()
    if encontrado is None:
        raise no_encontrado("cliente")
    return encontrado


# ---------------- Cliente ----------------

@cliente.get("/cuentas", response_model=list[ClienteResumen], summary="Cuentas de crédito propias")
def mis_cuentas(contexto: Contexto = Depends(solo_cliente)):
    return list(contexto.cuentas_cliente)


@cliente.get("/cuentas/{id_cliente}", response_model=ClienteResumen, summary="Una cuenta de crédito propia")
def mi_cuenta(id_cliente: IdRegistro, contexto: Contexto = Depends(solo_cliente)):
    for cuenta in contexto.cuentas_cliente:
        if cuenta.id_cliente == id_cliente:
            return cuenta
    raise no_encontrado("cliente")
